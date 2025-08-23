#!/usr/bin/env python3
"""
Simple refresh Monitor
Simplified apartment monitoring script with multi-page support
"""

import cv2
import numpy as np
import pyautogui
import time
import random
import os
import json
import sys
import argparse
from typing import Tuple, Optional
import playsound
from pytesseract import image_to_string
import requests
from dotenv import load_dotenv
import pyperclip
import fcntl  # For file locking

# Load environment variables
load_dotenv()

# Global lock file path
GLOBAL_LOCK_FILE = "/tmp/pagewatch_listing_lock"

def acquire_listing_lock(timeout: int = 30) -> Optional[int]:
    """
    Acquire a global lock for listing processing.
    Returns file descriptor if successful, None if timeout.
    """
    try:
        # Create lock file if it doesn't exist
        lock_fd = os.open(GLOBAL_LOCK_FILE, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o666)
        
        # Try to acquire exclusive lock with timeout
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                # Write current process info to lock file
                os.write(lock_fd, f"{os.getpid()}:{time.time()}\n".encode())
                print("🔒 Acquired listing processing lock")
                return lock_fd
            except BlockingIOError:
                print("⏳ Waiting for other instance to finish listing processing...")
                time.sleep(0.5)
                continue
        
        # Timeout reached
        os.close(lock_fd)
        print("⚠️ Timeout waiting for listing lock")
        return None
        
    except Exception as e:
        print(f"✗ Error acquiring lock: {e}")
        return None

def release_listing_lock(lock_fd: int):
    """Release the global listing lock."""
    try:
        if lock_fd is not None:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
            # Clean up lock file
            try:
                os.unlink(GLOBAL_LOCK_FILE)
            except FileNotFoundError:
                pass
            print("🔓 Released listing processing lock")
    except Exception as e:
        print(f"✗ Error releasing lock: {e}")

def get_page_folder(page_name: str) -> str:
    return os.path.join("pages", page_name)

def get_config_file(page_name: str) -> str:
    return os.path.join(get_page_folder(page_name), "config.json")

def get_temp_image_path(page_name: str) -> str:
    return os.path.join(get_page_folder(page_name), "temp.png")

def get_log_file(page_name: str) -> str:
    return os.path.join(get_page_folder(page_name), "monitor.log")

def ensure_page_folder(page_name: str):
    folder = get_page_folder(page_name)
    os.makedirs(folder, exist_ok=True)
    return folder

def save_config(page_name: str, refresh_pos: Tuple[int, int], screenshot_area: Tuple[int, int, int, int], listing_area: Tuple[int, int, int, int] = (0, 0, 0, 0), opener: bool = False, wait_on_load: int = 5):
    """Save configuration to JSON file for a specific page"""
    ensure_page_folder(page_name)
    config_file = get_config_file(page_name)
    
    config = {
        "page_name": page_name,
        "refresh_button": {"x": refresh_pos[0], "y": refresh_pos[1]},
        "screenshot_area": {
            "x": screenshot_area[0],
            "y": screenshot_area[1], 
            "width": screenshot_area[2],
            "height": screenshot_area[3]
        },
        "listing_area": {
            "x": listing_area[0],
            "y": listing_area[1], 
            "width": listing_area[2],
            "height": listing_area[3]
        },
        "opener": opener,
        "wait_on_load": wait_on_load
    }
    
    with open(config_file, 'w') as f:
        json.dump(config, f, indent=2)
    
    print(f"✓ Configuration saved to {config_file}")

def load_config(page_name: str):
    """Load configuration from JSON file for a specific page"""
    config_file = get_config_file(page_name)
    if not os.path.exists(config_file):
        return None
    
    try:
        with open(config_file, 'r') as f:
            config = json.load(f)
        
        refresh_pos = (config["refresh_button"]["x"], config["refresh_button"]["y"])
        screenshot_area = (
            config["screenshot_area"]["x"],
            config["screenshot_area"]["y"],
            config["screenshot_area"]["width"],
            config["screenshot_area"]["height"]
        )
        listing_area = (
            config["listing_area"]["x"],
            config["listing_area"]["y"],
            config["listing_area"]["width"],
            config["listing_area"]["height"]
        )
        opener = config.get("opener", False)
        wait_on_load = config.get("wait_on_load", 5)
        
        return refresh_pos, screenshot_area, listing_area, opener, wait_on_load
    
    except Exception as e:
        print(f"✗ Error loading config: {e}")
        return None

def wait_for_right_click(instruction: str) -> Tuple[int, int]:
    """Wait for a right click and return the position"""
    import pynput.mouse as mouse
    
    print(f"\n{instruction}")
    print("👆 RIGHT-CLICK when your mouse is in the correct position...")
    print("   (Take your time, no rush!)")
    
    click_position = None
    
    def on_click(x, y, button, pressed):
        nonlocal click_position
        if button == mouse.Button.right and pressed:
            click_position = (int(x), int(y))
            return False  # Stop listener
    
    # Start mouse listener
    with mouse.Listener(on_click=on_click) as listener:
        listener.join()
    
    # Ensure we have a valid position
    if click_position is None:
        raise RuntimeError("Failed to capture click position")
    
    return click_position

def setup_mode(page_name: str):
    """Interactive setup mode to define positions for a specific page"""
    input("Press Enter when ready to start setup...")
    
    # Step 0: Check if page is an opener
    try:
        wait_on_load = int(input("\nEnter wait time after refresh (in seconds, default 5): ").strip())
    except ValueError:
        print("⚠️ Invalid input. Using default wait time of 5 seconds.")
        wait_on_load = 5
    is_opener = input("Is this page an opener (opens listings in new windows)? (y/N): ").strip().lower() == 'y'
    
    # Step 1: Refresh button
    refresh_pos = wait_for_right_click("1️⃣  Position your mouse on the REFRESH BUTTON")
    print(f"✓ Refresh button position: {refresh_pos}")
    
    # Step 2: Top-left corner
    mp_top_left = wait_for_right_click("2️⃣  Position your mouse on the TOP-LEFT corner of the listings area")
    print(f"✓ Top-left corner: {mp_top_left}")
    
    # Step 3: Bottom-right corner
    mp_bottom_right = wait_for_right_click("3️⃣  Position your mouse on the BOTTOM-RIGHT corner of the listings area")
    print(f"✓ Bottom-right corner: {mp_bottom_right}")
    
        # Calculate screenshot area
    mp_screenshot_area = (
        mp_top_left[0],
        mp_top_left[1],
        mp_bottom_right[0] - mp_top_left[0],  # width
        mp_bottom_right[1] - mp_top_left[1]   # height
    )
    
    listing_screenshot_area = (0, 0, 0, 0)
    
    if not is_opener:
        # Step 4: listing page area
        print("\n📋 Now open a listing in your browser, then:\n")
        listing_top_left = wait_for_right_click("4️⃣  Position your mouse on the TOP-LEFT corner of the listing content area")
        print(f"✓ Listing page top-left corner: {listing_top_left}")
        
        listing_bottom_right = wait_for_right_click("5️⃣  Position your mouse on the BOTTOM-RIGHT corner of the listing content area")
        print(f"✓ Listing page bottom-right corner: {listing_bottom_right}")
        
        # Calculate listing area
        listing_screenshot_area = (
            listing_top_left[0],
            listing_top_left[1],
            listing_bottom_right[0] - listing_top_left[0],  # width
            listing_bottom_right[1] - listing_top_left[1]   # height
        )
    
    save_config(page_name, refresh_pos, mp_screenshot_area, listing_screenshot_area, is_opener, wait_on_load)
    
    print(f"\n✅ Setup complete for page '{page_name}'!")
    print(f"Run the script normally to start monitoring: python refresh_monitor.py -p {page_name}")

def find_and_click_refresh(refresh_pos: Optional[Tuple[int, int]] = None):
    """Find and click the refresh button using saved position"""
    try:
        if refresh_pos:
            # Use saved position
            pyautogui.click(refresh_pos[0], refresh_pos[1])
            return True
        else:
            # Fallback: use F5
            print("! No refresh position configured, using F5")
            pyautogui.press('f5')
            return True
    except Exception as e:
        print(f"✗ Error clicking refresh: {e}")
        return False

def take_screenshot_area(x: int, y: int, width: int, height: int) -> Optional[np.ndarray]:
    """Take screenshot of specific area"""
    try:
        screenshot = pyautogui.screenshot(region=(x, y, width, height))
        screenshot_np = np.array(screenshot)
        screenshot_bgr = cv2.cvtColor(screenshot_np, cv2.COLOR_RGB2BGR)
        return screenshot_bgr
    
    except Exception as e:
        print(f"✗ Error taking screenshot: {e}")
        return None

def are_images_similar(current_screenshot: np.ndarray, temp_path: str, similarity_threshold: float = 0.98) -> bool:
    """
    Aggressively compare screenshots with position-sensitive pixel analysis
    Returns True if images are similar enough
    """
    try:
        # Load the previous image
        previous_img = cv2.imread(temp_path)
        
        if previous_img is None:
            print("! Could not load previous image")
            return False
        
        # Ensure both images are the same size
        if current_screenshot.shape != previous_img.shape:
            print("! Images have different dimensions")
            return False
        
        # Convert to grayscale for comparison
        current_gray = cv2.cvtColor(current_screenshot, cv2.COLOR_BGR2GRAY)
        previous_gray = cv2.cvtColor(previous_img, cv2.COLOR_BGR2GRAY)
        
        # Method 1: Pixel-perfect difference counting
        # Find pixels that differ by more than a small threshold
        pixel_diff = np.abs(current_gray.astype(np.int16) - previous_gray.astype(np.int16))
        significant_changes = pixel_diff > 10  # Pixels that changed by more than 10 intensity levels
        
        total_pixels = current_gray.shape[0] * current_gray.shape[1]
        changed_pixels = np.sum(significant_changes)
        pixel_similarity = 1 - (changed_pixels / total_pixels)
        
        h, w = current_gray.shape
        grid_size = 8  # 8x8 grid
        section_h, section_w = h // grid_size, w // grid_size
        
        histogram_differences = []
        
        for i in range(grid_size):
            for j in range(grid_size):
                y1, y2 = i * section_h, (i + 1) * section_h
                x1, x2 = j * section_w, (j + 1) * section_w
                
                # Extract sections
                current_section = current_gray[y1:y2, x1:x2]
                previous_section = previous_gray[y1:y2, x1:x2]
                
                # Calculate histograms
                current_hist = cv2.calcHist([current_section], [0], None, [256], [0, 256])
                previous_hist = cv2.calcHist([previous_section], [0], None, [256], [0, 256])
                
                # Compare histograms using correlation
                correlation = cv2.compareHist(current_hist, previous_hist, cv2.HISTCMP_CORREL)
                histogram_differences.append(correlation)
        
        histogram_similarity = np.mean(histogram_differences)
        
        # Method 3: Edge detection comparison (sensitive to structural changes)
        current_edges = cv2.Canny(current_gray, 50, 150)
        previous_edges = cv2.Canny(previous_gray, 50, 150)
        
        edge_diff = np.abs(current_edges.astype(np.int16) - previous_edges.astype(np.int16))
        edge_changes = np.sum(edge_diff > 0)
        edge_similarity = 1 - (edge_changes / total_pixels)
        
        combined_similarity = (
            0.5 * pixel_similarity +      # 50% weight on pixel-perfect comparison
            0.3 * histogram_similarity +   # 30% weight on histogram comparison
            0.2 * edge_similarity          # 20% weight on edge comparison
        )
        
        if (changed_pixels / total_pixels) > 0.05:
            print(f"📊 Changed pixels: {changed_pixels}/{total_pixels} ({100*changed_pixels/total_pixels:.2f}%)")
        
        return bool(combined_similarity >= similarity_threshold)
        
    except Exception as e:
        print(f"✗ Error comparing images: {e}")
        return False


def bot_message(message: str) -> bool:
    """Send a message via Telegram bot"""
    try:
        bot_token = os.getenv('BOT_TOKEN')
        chat_id = os.getenv('CHAT_ID')
        
        if not bot_token or not chat_id:
            print("⚠️ Bot token or chat ID not found in environment variables")
            return False
        
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": message}
        
        response = requests.post(url, data=payload)
        response_data = response.json()
        
        if response_data.get('ok'):
            print(f"✓ Message sent to Telegram")
            return True
        else:
            print(f"✗ Failed to send Telegram message: {response_data}")
            return False
            
    except Exception as e:
        print(f"✗ Error sending Telegram message: {e}")
        return False



def handle_new_listing(page_name: str, topleft: Tuple[int, int] = (0,0), bottomright: Tuple[int, int] = (0,0),
                       listing_top_left: Tuple[int, int] = (0,0), listing_bottom_right: Tuple[int, int] = (0,0),
                       opener: bool = False):
    """Handle detection of a new listing for a specific page"""
    # Acquire global lock to prevent interference from other instances
    lock_fd = acquire_listing_lock(timeout=30)
    if lock_fd is None:
        print("❌ Could not acquire listing lock, skipping this detection")
        return
    
    try:
        # play a loud sound (we're on popos)
        alert_file = "media/alert.mp3"
        playsound.playsound(alert_file)
        
        # click on the middle of the screenshot area
        mid_x = (topleft[0] + bottomright[0]) // 2
        mid_y = (topleft[1] + bottomright[1]) // 2
        pyautogui.click(mid_x, mid_y)
        
        #wait for the url to load to the adress bar
        if opener:
            time.sleep(3)
        else:
            time.sleep(0.35)
        
        # copy the link of the page (ctrl+l, ctrl+c, esc, esc)
        pyautogui.keyDown('ctrl')
        pyautogui.press('l')
        pyautogui.press('c')
        pyautogui.keyUp('ctrl')
        pyautogui.press('esc')
        pyautogui.press('esc')
        print("🔗 Link copied to clipboard!")
        url = pyperclip.paste()
        notification_message = f"🏠 NEW LISTING DETECTED!\n\nURL: {url}"
        
        if opener:
            # for safety, click once more to focus the page
            pyautogui.keyDown('ctrl')
            pyautogui.press('w')
            pyautogui.keyUp('ctrl')
        
        else:
            # take screenshot of the listing area
            listing_screenshot = take_screenshot_area(
                listing_top_left[0], listing_top_left[1],
                listing_bottom_right[0] - listing_top_left[0],
                listing_bottom_right[1] - listing_top_left[1]
            )
            # Perform OCR on the listing screenshot
            try:
                if listing_screenshot is not None:
                    # Save the listing screenshot for reference
                    listing_screenshot_path = os.path.join(get_page_folder(page_name), f"listing_{int(time.time())}.png")
                    cv2.imwrite(listing_screenshot_path, listing_screenshot)
                    
                    gray_listing = cv2.cvtColor(listing_screenshot, cv2.COLOR_BGR2GRAY)
                    ocr_result = image_to_string(gray_listing, lang='fra')
                    notification_message += f"\n{ocr_result}"
                    
                else:
                    print("✗ Failed to capture listing screenshot for OCR")
                    
            except Exception as e:
                print(f"✗ Error during OCR: {e}")
        
        try:
            # Create notification message
            bot_message(notification_message)
            
        except Exception as e:
            print(f"✗ Error sending Telegram notification: {e}")
            
    finally:
        # Always release the lock, even if an error occurred
        release_listing_lock(lock_fd)
    

def main(page_name: str):
    """Main monitoring loop for a specific page"""
    
    config = load_config(page_name)
    if not config:
        print(f"❌ No configuration found for page '{page_name}'!")
        print(f"Run with --setup to configure the monitor first:")
        print(f"   python refresh_monitor.py -p {page_name} --setup")
        return
    
    refresh_pos, mp_screenshot_area, listing_screenshot_area, opener, wait_on_load = config
    SCREENSHOT_X, SCREENSHOT_Y, SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT = mp_screenshot_area
    LISTING_X, LISTING_Y, LISTING_WIDTH, LISTING_HEIGHT = listing_screenshot_area
    
    SIMILARITY_THRESHOLD = 0.99  # How similar images need to be (0.0 to 1.0)
    TEMP_IMAGE_PATH = get_temp_image_path(page_name)
    
    print(f"🔎 Starting monitor for page: {page_name}")
    cycle_count = 0
    
    try:
        while True:
            cycle_count += 1
            loop_text = f"🔄 Cycle #{cycle_count} [{page_name}]"
            
            # Step 1: Click refresh button
            if not find_and_click_refresh(refresh_pos):
                print("⚠️  Failed to refresh, continuing anyway...")
            time.sleep(wait_on_load)
            
            # Step 3: Take screenshot of specific area
            current_screenshot = take_screenshot_area(
                SCREENSHOT_X, SCREENSHOT_Y, 
                SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT
            )
            
            if current_screenshot is None:
                print("✗ Failed to take screenshot, skipping this cycle")
                continue
            
            # Step 4: Compare with previous screenshot
            if not os.path.exists(TEMP_IMAGE_PATH):
                print(f"📁 {TEMP_IMAGE_PATH} doesn't exist, creating it...")
                cv2.imwrite(TEMP_IMAGE_PATH, current_screenshot)
                print(f"✓ Saved first screenshot as {TEMP_IMAGE_PATH}")
            else:
                # Compare images
                if not are_images_similar(current_screenshot, TEMP_IMAGE_PATH, SIMILARITY_THRESHOLD):
                    print("🆕 DISSIMILAR - Possible new listing detected!")
                    handle_new_listing(
                        page_name,
                        (SCREENSHOT_X, SCREENSHOT_Y),
                        (SCREENSHOT_X + SCREENSHOT_WIDTH, SCREENSHOT_Y + SCREENSHOT_HEIGHT),
                        (LISTING_X, LISTING_Y),
                        (LISTING_X + LISTING_WIDTH, LISTING_Y + LISTING_HEIGHT),
                        opener
                    )
                
                # Save current screenshot as new temp.png
                cv2.imwrite(TEMP_IMAGE_PATH, current_screenshot)
            
            # Wait for next cycle (25-35 seconds with random variation)
            wait_time = max(7, 20 + sum(np.random.normal(0, 3) for _ in range(10)) / 10 + np.random.uniform(-5, 5))
            print(loop_text + f", waiting {wait_time:.1f} seconds until next check...")
            time.sleep(wait_time)
            
    except KeyboardInterrupt:
        print(f"\n🛑 Monitoring stopped by user for page '{page_name}'")
        print(f"📊 Completed {cycle_count} monitoring cycles")
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")

def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(description='LeBonCoin Monitor - Multi-page support')
    parser.add_argument('-p', '--page', type=str, required=True, 
                       help='Page name to monitor (creates separate config and folder)')
    parser.add_argument('--setup', action='store_true', 
                       help='Run setup mode to configure the page')
    parser.add_argument('--test', action='store_true',
                       help='Test the new listing detection for the page')
    
    return parser.parse_args()

if __name__ == "__main__":
    try:
        args = parse_arguments()
        page_name = args.page
        
        if args.setup:
            setup_mode(page_name)
        elif args.test:
            config = load_config(page_name)
            if not config:
                print(f"❌ No configuration found for page '{page_name}'!")
                print(f"Run with --setup to configure the monitor first:")
                print(f"   python refresh_monitor.py -p {page_name} --setup")
            else:
                refresh_pos, mp_screenshot_area, listing_screenshot_area, opener, wait_on_load = config
                SCREENSHOT_X, SCREENSHOT_Y, SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT = mp_screenshot_area
                LISTING_X, LISTING_Y, LISTING_WIDTH, LISTING_HEIGHT = listing_screenshot_area
                handle_new_listing(
                    page_name,
                    (SCREENSHOT_X, SCREENSHOT_Y),
                    (SCREENSHOT_X + SCREENSHOT_WIDTH, SCREENSHOT_Y + SCREENSHOT_HEIGHT),
                    (LISTING_X, LISTING_Y),
                    (LISTING_X + LISTING_WIDTH, LISTING_Y + LISTING_HEIGHT),
                    opener
                )
        else:
            # Check if configuration exists
            config_file = get_config_file(page_name)
            if not os.path.exists(config_file):
                print(f"❌ No configuration found for page '{page_name}'!")
                print("🔧 Running setup automatically...")
                print()
                setup_mode(page_name)
            else:
                print(f"✅ Configuration found for page '{page_name}'.")
                main(page_name)
                
    except SystemExit:
        # Handle argparse help/error
        print("\n📖 USAGE EXAMPLES:")
        print("Setup a new page:")
        print("   python refresh_monitor.py -p paris_17_apartments --setup")
        print("\nStart monitoring a page:")
        print("   python refresh_monitor.py -p paris_17_apartments")
        print("\nTest detection for a page:")
        print("   python refresh_monitor.py -p paris_17_apartments --test")
        print("\n🔄 You can run multiple instances for different pages simultaneously!")
    except Exception as e:
        print(f"💥 Error: {e}")
        print("Use --help for usage information")