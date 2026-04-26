from app.models import Framework


def build_prompt(framework: Framework, page_context: str, url: str) -> str:
    framework_instructions = ""

    if framework.value == "selenium":
        framework_instructions = """
FRAMEWORK: Selenium + Python + pytest

Use these exact imports:
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
import pytest

Page Object Model requirements:
- Class name based on page functionality (e.g., LoginPage, HomePage)
- Constructor takes driver as argument and stores it as self.driver
- Use explicit waits (WebDriverWait) not time.sleep()
- Locator strategy priority: ID > CSS > XPATH
- Each interactive element gets its own locator property
- Methods return self for chaining where appropriate
- Include a wait_for_page_load method

Test class requirements:
- Use pytest fixtures for driver setup/teardown
- @pytest.fixture with scope="function"
- Use Chrome webdriver with headless option for CI compatibility
- Test method names: test_[action]_[expected_result]
- Each test is independent and can run in isolation
- Include setup: navigate to URL before each test
- Use assertions with clear error messages
- Group related tests in the same test class
"""
    else:
        framework_instructions = """
FRAMEWORK: Playwright + Python + pytest

Use these exact imports:
from playwright.sync_api import Page, expect, sync_playwright
import pytest

Page Object Model requirements:
- Class name based on page functionality (e.g., LoginPage, HomePage)
- Constructor takes page (Playwright Page object) as argument
- Store page as self.page
- Use Playwright locators: page.locator(), page.get_by_role(),
  page.get_by_label(), page.get_by_placeholder(), page.get_by_text()
- Use expect() for assertions with auto-retry
- Auto-waiting is built in, no explicit waits needed
- Methods return self for chaining where appropriate

Test class requirements:
- Use @pytest.fixture for browser and page setup
- Use sync_playwright context manager in fixtures
- Test method names: test_[action]_[expected_result]
- Each test is independent and can run in isolation
- Include proper browser cleanup in fixtures
- Use expect() assertions for better error messages
"""

    return f"""You are an expert QA automation engineer. Generate professional E2E test code for the following web page.

TARGET URL: {url}

PAGE ANALYSIS:
{page_context if page_context else "Analyze the provided screenshot to identify all interactive UI elements including buttons, inputs, links, forms, and any testable components."}

{framework_instructions}

REQUIREMENTS:
1. Generate TWO separate Python files:
   - File 1: Page Object class (```python code block)
   - File 2: Test class with minimum 6 test cases (```python code block)

2. Tests must cover:
   - Happy path scenarios (successful user interactions)
   - Form validation and error states where applicable
   - Navigation flows between pages/sections
   - Form submissions and input interactions if present
   - Any unique UI elements or components found
   - Edge cases like empty inputs, boundary values

3. Code quality requirements:
   - Real, runnable code with no pseudocode or placeholders
   - Meaningful assertions that verify expected behavior
   - Clear test names that describe what is being tested
   - Comments only for complex locators or non-obvious logic
   - Proper error handling and wait strategies
   - Follow PEP 8 style guidelines

4. Element selection rules:
   - Use ONLY elements found in the page analysis above
   - Do NOT invent elements that don't exist on the page
   - Prefer data-testid/data-cy attributes when available
   - Use stable selectors that won't break with minor UI changes

Generate the complete code now. Output ONLY the two Python code blocks, no explanation before or after."""
