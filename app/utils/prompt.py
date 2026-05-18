import re
from app.models import Framework


def extract_elements_from_context(page_context: str) -> list[dict]:
    """
    Parse page_context to extract element info (id, name, data-testid, text).
    Returns list of dicts with 'var_name' and 'selector' keys.
    """
    if not page_context:
        return []

    elements = []
    seen_vars = set()

    # Pattern to find id="..." or id='...'
    id_pattern = r'id=["\']([^"\']+)["\']'
    ids_found = re.findall(id_pattern, page_context)
    for elem_id in ids_found:
        var_name = elem_id.replace('-', '_').replace(' ', '_').lower()
        if var_name not in seen_vars:
            elements.append({'var_name': var_name, 'selector': f'#{elem_id}', 'type': 'id'})
            seen_vars.add(var_name)

    # Pattern to find data-testid="..." or data-test="..."
    testid_pattern = r'data-test(?:id)?=["\']([^"\']+)["\']'
    testids_found = re.findall(testid_pattern, page_context)
    for testid in testids_found:
        var_name = testid.replace('-', '_').replace(' ', '_').lower()
        if var_name not in seen_vars:
            elements.append({'var_name': var_name, 'selector': f"[data-testid='{testid}']", 'type': 'testid'})
            seen_vars.add(var_name)

    # Pattern to find name="..." (only if not already found)
    name_pattern = r'name=["\']([^"\']+)["\']'
    names_found = re.findall(name_pattern, page_context)
    for name in names_found:
        var_name = name.replace('-', '_').replace(' ', '_').lower()
        if var_name not in seen_vars:
            elements.append({'var_name': var_name, 'selector': f"[name='{name}']", 'type': 'name'})
            seen_vars.add(var_name)

    # Look for buttons/links by text content patterns like: >Submit<, >Login<
    button_text_pattern = r'>([A-Z][a-zA-Z\s]{2,20})<'
    buttons_found = re.findall(button_text_pattern, page_context)
    for btn_text in buttons_found[:5]:
        var_name = btn_text.strip().replace(' ', '_').lower() + '_btn'
        if var_name not in seen_vars:
            elements.append({'var_name': var_name, 'selector': btn_text.strip(), 'type': 'text'})
            seen_vars.add(var_name)

    return elements


def build_page_object_class(elements: list[dict], framework: Framework, class_name: str = "PageObject") -> str:
    """
    Build the complete PageObject class with __init__ method containing all locators.
    """
    if framework.value == "selenium":
        lines = [
            f"class {class_name}:",
            '    """Page Object with pre-defined locators from scraped page."""',
            "",
            "    def __init__(self, driver):",
            "        self.driver = driver",
            "        self.wait = WebDriverWait(driver, 10)",
        ]
        for elem in elements:
            if elem['type'] == 'id':
                lines.append(f"        self.{elem['var_name']} = (By.ID, \"{elem['selector'][1:]}\")")
            elif elem['type'] == 'testid':
                lines.append(f"        self.{elem['var_name']} = (By.CSS_SELECTOR, \"{elem['selector']}\")")
            elif elem['type'] == 'name':
                lines.append(f"        self.{elem['var_name']} = (By.CSS_SELECTOR, \"{elem['selector']}\")")
            elif elem['type'] == 'text':
                lines.append(f"        self.{elem['var_name']} = (By.XPATH, \"//*[contains(text(), '{elem['selector']}')]\")")
    else:
        lines = [
            f"class {class_name}:",
            '    """Page Object with pre-defined locators from scraped page."""',
            "",
            "    def __init__(self, page: Page):",
            "        self.page = page",
        ]
        for elem in elements:
            if elem['type'] == 'text':
                lines.append(f"        self.{elem['var_name']} = self.page.get_by_text(\"{elem['selector']}\")")
            else:
                lines.append(f"        self.{elem['var_name']} = self.page.locator(\"{elem['selector']}\")")

    return "\n".join(lines)


def build_prompt(framework: Framework, page_context: str, url: str) -> str:
    """Build the main prompt with pre-generated PageObject class."""
    fw = "Selenium" if framework.value == "selenium" else "Playwright"

    # Extract elements and build complete PageObject class
    elements = extract_elements_from_context(page_context)
    element_names = [e['var_name'] for e in elements]

    # Determine class name from URL
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url if url.startswith('http') else f'https://{url}')
        domain = parsed.netloc.replace('www.', '').split('.')[0]
        class_name = domain.capitalize() + "Page" if domain else "PageObject"
    except:
        class_name = "PageObject"

    pre_built_class = build_page_object_class(elements, framework, class_name)

    if framework.value == "selenium":
        imports = """from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pytest"""
    else:
        imports = """from playwright.sync_api import Page, expect, sync_playwright
import pytest"""

    return f"""Generate {fw} + pytest E2E tests for: {url}

{imports}

=== PAGE OBJECT CLASS (ALREADY WRITTEN - DO NOT MODIFY) ===
The following PageObject class has locators extracted directly from the actual page.
You MUST use this class exactly as written. Do NOT redefine it or change any locators.

```python
{pre_built_class}
```

=== YOUR TASK ===
Write ONLY a Test class that:
1. Uses the {class_name} class above (import it or include it)
2. Has 15-20 test methods using the exact attribute names: {', '.join(element_names) if element_names else 'see class above'}
3. Uses pytest fixtures for setup/teardown
4. Tests user interactions with the elements defined in {class_name}

Do NOT:
- Redefine the PageObject class
- Change any locator selectors
- Add new locators not in the class above
- Use generic selectors like #username or [data-test='password']

=== OUTPUT FORMAT ===
Output exactly TWO ```python code blocks:
1. First block: The {class_name} class exactly as shown above (copy it verbatim)
2. Second block: Your Test class with pytest fixtures and 15-20 test methods

The test methods should use self.page_object.{element_names[0] if element_names else 'element_name'} style access."""


def build_short_prompt(framework: Framework, page_context: str, url: str) -> str:
    """Build a shorter prompt for retry attempts."""
    fw = "Selenium" if framework.value == "selenium" else "Playwright"

    elements = extract_elements_from_context(page_context)
    element_names = [e['var_name'] for e in elements]

    pre_built_class = build_page_object_class(elements, framework, "PageObject")

    if framework.value == "selenium":
        imports = "from selenium.webdriver.common.by import By\nimport pytest"
    else:
        imports = "from playwright.sync_api import Page, expect\nimport pytest"

    return f"""{fw} + pytest tests for {url}

{imports}

PAGE OBJECT (use exactly, don't modify):
```python
{pre_built_class}
```

Write a Test class with 10+ test methods using these attributes: {', '.join(element_names)}
Output two ```python blocks: the PageObject above (copy exactly), then your Test class."""


def build_screenshot_prompt(framework: Framework, url: str) -> str:
    """Build prompt for screenshot-based test generation (no scraped page context)."""
    fw = "Selenium" if framework.value == "selenium" else "Playwright"

    if framework.value == "selenium":
        imports = """from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pytest"""
    else:
        imports = """from playwright.sync_api import Page, expect, sync_playwright
import pytest"""

    return f"""Analyze the UI screenshot provided and generate {fw} + pytest Page Object Model tests based on the visible elements.

{imports}

=== YOUR TASK ===
1. Look at the screenshot and identify all interactive elements (inputs, buttons, links, forms)
2. Create a PageObject class with locators for each element you can see
   - Use descriptive names based on what you see (e.g., username_input, login_button)
   - Use the most reliable selectors: id, data-testid, name attributes when visible
   - For elements without clear attributes, use descriptive CSS selectors or text content
3. Write 15-20 test methods that test user interactions with these elements

=== OUTPUT FORMAT ===
Output exactly TWO ```python code blocks:
1. First block: A PageObject class with locators for all visible elements
2. Second block: A Test class with pytest fixtures and 15-20 test methods

Example locator style for {fw}:
{('self.username = (By.ID, "username")' if framework.value == "selenium" else 'self.username = self.page.locator("#username")')}

Focus on testing realistic user flows based on what the UI appears to support."""


# Keep backward compatibility
def extract_locators_from_context(page_context: str, framework: Framework) -> tuple[str, list[str]]:
    """Legacy function for backward compatibility."""
    elements = extract_elements_from_context(page_context)
    element_names = [e['var_name'] for e in elements]

    locator_lines = []
    for elem in elements:
        if framework.value == "selenium":
            if elem['type'] == 'id':
                locator_lines.append(f"        self.{elem['var_name']} = (By.ID, \"{elem['selector'][1:]}\")")
            elif elem['type'] == 'text':
                locator_lines.append(f"        self.{elem['var_name']} = (By.XPATH, \"//*[contains(text(), '{elem['selector']}')]\")")
            else:
                locator_lines.append(f"        self.{elem['var_name']} = (By.CSS_SELECTOR, \"{elem['selector']}\")")
        else:
            if elem['type'] == 'text':
                locator_lines.append(f"        self.{elem['var_name']} = self.page.get_by_text(\"{elem['selector']}\")")
            else:
                locator_lines.append(f"        self.{elem['var_name']} = self.page.locator(\"{elem['selector']}\")")

    return "\n".join(locator_lines), element_names
