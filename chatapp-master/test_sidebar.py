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
        
        page.click('#sidebarMoreBtn')
        page.wait_for_selector('#sidebarDropdown', state='visible')
        page.eval_on_selector('#newGroupMenuBtn', 'el => el.click()')
        
        res = page.evaluate('''() => {
            const el = document.getElementById('newGroupModal');
            const parent = el.parentElement;
            return {
                el_bb: el.getBoundingClientRect(),
                el_display: window.getComputedStyle(el).display,
                el_position: window.getComputedStyle(el).position,
                el_inset: window.getComputedStyle(el).inset,
                el_width: window.getComputedStyle(el).width,
                el_height: window.getComputedStyle(el).height,
                
                parent_tag: parent.tagName,
                parent_class: parent.className,
                parent_bb: parent.getBoundingClientRect(),
                parent_position: window.getComputedStyle(parent).position,
                parent_overflow: window.getComputedStyle(parent).overflow,
                parent_transform: window.getComputedStyle(parent).transform,
                parent_filter: window.getComputedStyle(parent).filter
            };
        }''')
        print(res)
        browser.close()

if __name__ == "__main__":
    run()
