import httpx
import re
from typing import Optional
from urllib.parse import urlparse
from app.config import settings
from app.models import Framework, GenerateResponse, TestFile
from app.utils.prompt import build_prompt


async def generate_tests(
    framework: Framework,
    page_context: str,
    screenshot_b64: Optional[str],
    url: str
) -> GenerateResponse:
    prompt = build_prompt(framework, page_context, url)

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

    models = [settings.PRIMARY_MODEL, settings.FALLBACK_MODEL]
    last_error = None

    for model in models:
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
                        "model": model,
                        "messages": messages,
                        "max_tokens": 4000,
                        "temperature": 0.1
                    }
                )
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
        except Exception as e:
            last_error = e
            continue

    raise Exception(f"All models failed: {last_error}")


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
