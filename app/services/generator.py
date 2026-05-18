import httpx
import re
from typing import Optional
from urllib.parse import urlparse
from app.config import settings
from app.models import Framework, GenerateResponse, TestFile
from app.utils.prompt import build_prompt, build_short_prompt, build_screenshot_prompt, extract_elements_from_context, build_page_object_class


async def generate_tests(
    framework: Framework,
    page_context: str,
    screenshot_b64: Optional[str],
    url: str
) -> GenerateResponse:
    print(f"[DEBUG] page_context for {url} (first 500 chars):\n{page_context[:500] if page_context else 'EMPTY'}\n")
    print(f"[DEBUG] screenshot_b64 provided: {screenshot_b64 is not None}")

    # If screenshot is provided, use screenshot-specific prompt and vision model
    use_screenshot_mode = screenshot_b64 is not None
    model_to_use = settings.VISION_MODEL if use_screenshot_mode else settings.PRIMARY_MODEL
    print(f"[DEBUG] Using model: {model_to_use}")

    if not use_screenshot_mode:
        # Extract elements and build complete PageObject class from scraped context
        elements = extract_elements_from_context(page_context)
        element_names = [e['var_name'] for e in elements]
        pre_built_class = build_page_object_class(elements, framework)
        print(f"[DEBUG] Extracted {len(elements)} elements: {element_names}")
        print(f"[DEBUG] Pre-built PageObject class:\n{pre_built_class}\n")
    else:
        print(f"[DEBUG] Screenshot mode - AI will identify elements from image")

    last_error = None

    for attempt in range(2):
        if use_screenshot_mode:
            prompt = build_screenshot_prompt(framework, url)
        else:
            use_short_prompt = attempt > 0
            prompt = build_short_prompt(framework, page_context, url) if use_short_prompt else build_prompt(framework, page_context, url)

        print(f"[DEBUG] Attempt {attempt + 1}, prompt length: {len(prompt)} chars, screenshot_mode: {use_screenshot_mode}")

        messages = []
        if screenshot_b64:
            messages = [{
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{screenshot_b64}"
                        }
                    },
                    {
                        "type": "text",
                        "text": prompt
                    }
                ]
            }]
        else:
            messages = [{
                "role": "user",
                "content": prompt
            }]

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                        "HTTP-Referer": "https://flaky-ui.vercel.app",
                        "X-Title": "Flaky - AI Test Generator",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": model_to_use,
                        "messages": messages,
                        "max_tokens": 4000,
                        "temperature": 0.1
                    }
                )

                if response.status_code == 400:
                    print(f"[ERROR] OpenRouter 400: {response.text}")
                    last_error = Exception(f"HTTP 400: {response.text}")
                    continue

                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]

                files = parse_generated_code(content, framework, url)
                test_count = count_tests(files)

                return GenerateResponse(
                    success=True,
                    framework=framework.value,
                    url=url,
                    files=files,
                    summary=f"Generated {test_count} tests for {url}",
                    test_count=test_count
                )
        except httpx.HTTPStatusError as e:
            print(f"[ERROR] HTTP error on attempt {attempt + 1}: {e.response.status_code}")
            print(f"[ERROR] Response body: {e.response.text}")
            last_error = e
            continue
        except Exception as e:
            print(f"[ERROR] Exception on attempt {attempt + 1}: {e}")
            last_error = e
            continue

    raise Exception(f"All attempts failed: {last_error}")


def parse_generated_code(content: str, framework: Framework, url: str) -> list[TestFile]:
    try:
        parsed = urlparse(url if url.startswith('http') else f'https://{url}')
        domain = parsed.netloc.replace('www.', '').split('.')[0]
        if not domain or domain == 'uploaded':
            domain = 'page'
    except Exception:
        domain = 'page'

    domain = re.sub(r'[^a-zA-Z0-9]', '_', domain).lower()
    if not domain:
        domain = 'page'

    pattern = r'```python\n(.*?)```'
    blocks = re.findall(pattern, content, re.DOTALL)

    if not blocks:
        pattern_alt = r'```py\n(.*?)```'
        blocks = re.findall(pattern_alt, content, re.DOTALL)

    if not blocks:
        return [TestFile(
            filename=f"test_{domain}.py",
            content=content,
            language="python"
        )]

    if len(blocks) == 1:
        return [TestFile(
            filename=f"test_{domain}.py",
            content=blocks[0].strip(),
            language="python"
        )]

    files = []
    files.append(TestFile(
        filename=f"pages/{domain}_page.py",
        content=blocks[0].strip(),
        language="python"
    ))
    files.append(TestFile(
        filename=f"test_{domain}.py",
        content=blocks[1].strip(),
        language="python"
    ))

    for i, block in enumerate(blocks[2:], 3):
        files.append(TestFile(
            filename=f"test_{domain}_{i}.py",
            content=block.strip(),
            language="python"
        ))

    return files


def count_tests(files: list[TestFile]) -> int:
    count = 0
    for f in files:
        count += f.content.count('def test_')
    return max(count, 1)


def generate_tests_sync(framework, page_context, screenshot_b64, url):
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(
            generate_tests(framework, page_context, screenshot_b64, url)
        )
    finally:
        loop.close()
