from playwright.sync_api import sync_playwright
import asyncio
from concurrent.futures import ThreadPoolExecutor

executor = ThreadPoolExecutor(max_workers=2)


def _scrape_sync(url: str) -> str:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-dev-shm-usage',
                '--disable-gpu',
            ]
        )
        try:
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )

            page.goto(url, wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(2000)

            title = page.title()

            inputs = page.evaluate("""() => {
                const inputs = [];
                document.querySelectorAll('input, textarea').forEach(el => {
                    const label = el.labels?.[0]?.textContent?.trim() ||
                        document.querySelector(`label[for="${el.id}"]`)?.textContent?.trim() || '';
                    inputs.push({
                        tag: el.tagName.toLowerCase(),
                        type: el.type || 'text',
                        name: el.name || '',
                        id: el.id || '',
                        placeholder: el.placeholder || '',
                        label: label,
                        testId: el.dataset.testid || el.dataset.cy || '',
                        ariaLabel: el.getAttribute('aria-label') || ''
                    });
                });
                return inputs;
            }""")

            buttons = page.evaluate("""() => {
                const buttons = [];
                document.querySelectorAll('button, input[type="submit"], input[type="button"], [role="button"]').forEach(el => {
                    buttons.push({
                        tag: el.tagName.toLowerCase(),
                        text: el.textContent?.trim() || el.value || '',
                        type: el.type || '',
                        id: el.id || '',
                        testId: el.dataset.testid || el.dataset.cy || '',
                        ariaLabel: el.getAttribute('aria-label') || ''
                    });
                });
                return buttons;
            }""")

            links = page.evaluate("""() => {
                const links = [];
                document.querySelectorAll('a[href]').forEach(el => {
                    if (links.length < 20) {
                        links.push({
                            text: el.textContent?.trim()?.substring(0, 50) || '',
                            href: el.getAttribute('href') || ''
                        });
                    }
                });
                return links;
            }""")

            selects = page.evaluate("""() => {
                const selects = [];
                document.querySelectorAll('select').forEach(el => {
                    const options = Array.from(el.options).map(o => o.text).slice(0, 10);
                    selects.push({
                        id: el.id || '',
                        name: el.name || '',
                        options: options,
                        testId: el.dataset.testid || el.dataset.cy || ''
                    });
                });
                return selects;
            }""")

            checkboxes = page.evaluate("""() => {
                const items = [];
                document.querySelectorAll('input[type="checkbox"], input[type="radio"]').forEach(el => {
                    const label = el.labels?.[0]?.textContent?.trim() ||
                        document.querySelector(`label[for="${el.id}"]`)?.textContent?.trim() || '';
                    items.push({
                        type: el.type,
                        id: el.id || '',
                        name: el.name || '',
                        value: el.value || '',
                        label: label
                    });
                });
                return items;
            }""")

            forms = page.evaluate("""() => {
                const forms = [];
                document.querySelectorAll('form').forEach(form => {
                    const elements = [];
                    form.querySelectorAll('input, button, select, textarea').forEach(el => {
                        elements.push(el.tagName.toLowerCase() + (el.id ? '#' + el.id : ''));
                    });
                    forms.push({
                        id: form.id || '',
                        name: form.name || '',
                        action: form.action || '',
                        method: form.method || '',
                        elements: elements.slice(0, 15)
                    });
                });
                return forms;
            }""")

            test_attributes = page.evaluate("""() => {
                const attrs = [];
                document.querySelectorAll('[data-testid], [data-cy], [data-test]').forEach(el => {
                    const testid = el.dataset.testid || el.dataset.cy || el.dataset.test;
                    if (testid && attrs.length < 30) {
                        attrs.push({
                            attr: testid,
                            tag: el.tagName.toLowerCase(),
                            text: el.textContent?.trim()?.substring(0, 30) || ''
                        });
                    }
                });
                return attrs;
            }""")

            output = []
            output.append(f"PAGE TITLE: {title}")
            output.append(f"PAGE URL: {url}")
            output.append("")
            output.append("INTERACTIVE ELEMENTS:")

            output.append("=== INPUTS ===")
            for inp in inputs:
                parts = [f"input[type={inp['type']}]"]
                if inp['id']:
                    parts.append(f"id=\"{inp['id']}\"")
                if inp['name']:
                    parts.append(f"name=\"{inp['name']}\"")
                if inp['placeholder']:
                    parts.append(f"placeholder=\"{inp['placeholder']}\"")
                if inp['label']:
                    parts.append(f"label=\"{inp['label']}\"")
                if inp['testId']:
                    parts.append(f"data-testid=\"{inp['testId']}\"")
                if inp['ariaLabel']:
                    parts.append(f"aria-label=\"{inp['ariaLabel']}\"")
                output.append(f"- {' '.join(parts)}")

            output.append("")
            output.append("=== BUTTONS ===")
            for btn in buttons:
                parts = [f"{btn['tag']}"]
                if btn['text']:
                    parts.append(f"\"{btn['text'][:40]}\"")
                if btn['type']:
                    parts.append(f"type={btn['type']}")
                if btn['id']:
                    parts.append(f"id=\"{btn['id']}\"")
                if btn['testId']:
                    parts.append(f"data-testid=\"{btn['testId']}\"")
                if btn['ariaLabel']:
                    parts.append(f"aria-label=\"{btn['ariaLabel']}\"")
                output.append(f"- {' '.join(parts)}")

            output.append("")
            output.append("=== LINKS ===")
            for link in links:
                text = link['text'][:40] if link['text'] else "(no text)"
                output.append(f"- \"{text}\" href=\"{link['href']}\"")

            output.append("")
            output.append("=== SELECTS ===")
            for sel in selects:
                parts = ["select"]
                if sel['id']:
                    parts.append(f"id=\"{sel['id']}\"")
                if sel['name']:
                    parts.append(f"name=\"{sel['name']}\"")
                if sel['options']:
                    parts.append(f"options=[{', '.join(sel['options'][:5])}]")
                output.append(f"- {' '.join(parts)}")

            output.append("")
            output.append("=== CHECKBOXES/RADIOS ===")
            for cb in checkboxes:
                parts = [f"input[type={cb['type']}]"]
                if cb['id']:
                    parts.append(f"id=\"{cb['id']}\"")
                if cb['name']:
                    parts.append(f"name=\"{cb['name']}\"")
                if cb['label']:
                    parts.append(f"label=\"{cb['label']}\"")
                output.append(f"- {' '.join(parts)}")

            output.append("")
            output.append("=== FORMS ===")
            for form in forms:
                parts = ["form"]
                if form['id']:
                    parts.append(f"id=\"{form['id']}\"")
                if form['name']:
                    parts.append(f"name=\"{form['name']}\"")
                if form['method']:
                    parts.append(f"method={form['method']}")
                if form['elements']:
                    parts.append(f"contains: [{', '.join(form['elements'])}]")
                output.append(f"- {' '.join(parts)}")

            output.append("")
            output.append("=== TEST ATTRIBUTES ===")
            for attr in test_attributes:
                output.append(f"- data-testid=\"{attr['attr']}\" on <{attr['tag']}> \"{attr['text']}\"")

            result = "\n".join(output)

            if len(result) > 8000:
                result = result[:8000] + "\n... (truncated)"

            return result

        except Exception as e:
            raise Exception(f"Scraping failed: {str(e)}")
        finally:
            browser.close()


async def scrape_url(url: str) -> str:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(executor, _scrape_sync, url)
