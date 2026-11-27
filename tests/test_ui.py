from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By


def test_homepage_loads():
    opts = Options()
    opts.add_argument("--headless")
    driver = webdriver.Chrome(options=opts)
    try:
        driver.get("http://127.0.0.1:5000/")
        assert "RUET EventHub" in driver.title
        assert driver.find_element(By.ID, "login-btn")
    finally:
        driver.quit()