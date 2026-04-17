import time
from playwright.sync_api import sync_playwright

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.on("console", lambda msg: print(f"Browser console: {msg.text}"))
        
        page.goto('https://chatapp.webspidy.in')
        
        page.fill('#mobileInput', '6377068194')
        page.click('#sendOtpBtn')
        page.wait_for_selector('.otp-box')
        
        otps = page.query_selector_all('.otp-box')
        for i, box in enumerate(otps):
            box.fill(str(i+1))
            
        page.click('#verifyOtpBtn')
        page.wait_for_selector('#sidebarMoreBtn', timeout=10000)
        
        # Test Starred Messages
        print("Clicking More Button...")
        page.click('#sidebarMoreBtn')
        page.wait_for_selector('#sidebarDropdown', state='visible')
        
        print("Clicking Starred Messages...")
        page.click('#starredMessagesMenuBtn')
        
        # Check if modal is visible
        page.wait_for_selector('#starredMessagesModal', state='visible', timeout=5000)
        print("Starred Messages Modal is visible")
        
        # Check if loading indicator appeared
        loading = page.query_selector('.drawer-loading')
        if loading:
            print("Loading indicator appeared")
            
        # Wait a bit for fetch
        time.sleep(2)
        
        # Test closing
        page.click('#closeStarredMessagesBtn')
        page.wait_for_selector('#starredMessagesModal', state='hidden', timeout=2000)
        print("Starred Messages Modal closed")
        
        # Test App Lock
        print("Clicking More Button for App Lock...")
        page.click('#sidebarMoreBtn')
        page.click('#appLockMenuBtn')
        page.wait_for_selector('#appLockModal', state='visible', timeout=2000)
        print("App Lock Modal is visible")
        
        browser.close()

if __name__ == "__main__":
    run()
