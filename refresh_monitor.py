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

def get_page_folder(page_name: str) -> str:
    """Get the folder path for a specific page"""
    return os.path.join("pages", page_name)

def get_config_file(page_name: str) -> str:
    """Get the config file path for a specific page"""
    return os.path.join(get_page_folder(page_name), "config.json")

def get_temp_image_path(page_name: str) -> str:
    """Get the temp image path for a specific page"""
    return os.path.join(get_page_folder(page_name), "temp.png")

def get_log_file(page_name: str) -> str:
    """Get the log file path for a specific page"""
    return os.path.join(get_page_folder(page_name), "monitor.log")

def ensure_page_folder(page_name: str):
    """Ensure the page folder exists"""
    folder = get_page_folder(page_name)
    os.makedirs(folder, exist_ok=True)
    return folder

def save_config(page_name: str, refresh_pos: Tuple[int, int], screenshot_area: Tuple[int, int, int, int], listing_area: Tuple[int, int, int, int]):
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
        }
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
        
        return refresh_pos, screenshot_area, listing_area
    except Exception as e:
        print(f"✗ Error loading config: {e}")
        return None

def setup_mode(page_name: str):
    """Interactive setup mode to define positions for a specific page"""
    print("🔧 SETUP MODE")
    print("=" * 50)
    print(f"Setting up page: {page_name}")
    print("You will click 3 times to configure the monitor:")
    print("1. Position your mouse the refresh button")
    print("2. Position your mouse on the TOP-LEFT corner of the area to monitor")
    print("3. Position your mouse on the BOTTOM-RIGHT corner of the area to monitor")
    print()
    print("Make sure your browser is open with refresh search page!")
    print()
    
    input("Press Enter when ready to start setup...")
    
    positions = []
    
    # Step 1: Refresh button
    print("\n1️⃣  Position your mouse on the REFRESH BUTTON (you have 5 seconds)...")
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    
    # Wait for click
    refresh_pos = pyautogui.position()
    print(f"✓ Refresh button position: {refresh_pos}")
    time.sleep(1)
    
    # Step 2: Top-left corner
    print("\n2️⃣  Position your mouse on the TOP-LEFT corner of the listings area (you have 5 seconds)...")
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    
    mp_top_left = pyautogui.position()
    print(f"✓ Top-left corner: {mp_top_left}")
    time.sleep(1)
    
    # Step 3: Bottom-right corner
    print("\n3️⃣  Position your mouse on the BOTTOM-RIGHT corner of the listings area (you have 5 seconds)...")
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    
    mp_bottom_right = pyautogui.position()
    print(f"✓ Bottom-right corner: {mp_bottom_right}")
    
    # Step 4: listing page top-left corner
    input("\n Move to a listing and press Enter to continue...")
    print("\n Position your mouse on the listing page TOP-LEFT corner (you have 5 seconds)...")
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    listing_top_left = pyautogui.position()
    print(f"✓ Listing page top-left corner: {listing_top_left}")
    time.sleep(1)
    
    print("\n Position your mouse on the listing page BOTTOM-RIGHT corner (you have 5 seconds)...")
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    listing_bottom_right = pyautogui.position()
    print(f"✓ Listing page bottom-right corner: {listing_bottom_right}")
    
    # Calculate screenshot area
    mp_screenshot_area = (
        mp_top_left.x,
        mp_top_left.y,
        mp_bottom_right.x - mp_top_left.x,  # width
        mp_bottom_right.y - mp_top_left.y   # height
    )
    
    # Calculate listing area
    listing_screenshot_area = (
        listing_top_left.x,
        listing_top_left.y,
        listing_bottom_right.x - listing_top_left.x,  # width
        listing_bottom_right.y - listing_top_left.y   # height
    )
    
    print("\n📊 CONFIGURATION SUMMARY:")
    print(f"� Page: {page_name}")
    print(f"�🔄 Refresh button: ({refresh_pos.x}, {refresh_pos.y})")
    print(f"📷 Screenshot area: ({mp_screenshot_area[0]}, {mp_screenshot_area[1]}) {mp_screenshot_area[2]}x{mp_screenshot_area[3]}")
    print(f"🏠 Listing area: ({listing_screenshot_area[0]}, {listing_screenshot_area[1]}) {listing_screenshot_area[2]}x{listing_screenshot_area[3]}")
    
    # Save configuration
    save_config(page_name, refresh_pos, mp_screenshot_area, listing_screenshot_area)
    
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

def take_screenshot_area(x: int, y: int, width: int, height: int) -> np.ndarray:
    """Take screenshot of specific area"""
    try:
        # Take screenshot of the specified region
        screenshot = pyautogui.screenshot(region=(x, y, width, height))
        # Convert to numpy array for opencv
        screenshot_np = np.array(screenshot)
        # Convert RGB to BGR for opencv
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
        
        # Method 2: Position-weighted histogram comparison
        # Divide image into grid and compare histograms of each section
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
        
        # Combine all methods with weights
        # Pixel similarity is most important, edges detect structural changes,
        # histograms catch color/brightness changes
        combined_similarity = (
            0.5 * pixel_similarity +      # 50% weight on pixel-perfect comparison
            0.3 * histogram_similarity +   # 30% weight on histogram comparison
            0.2 * edge_similarity          # 20% weight on edge comparison
        )
        
        # print(f"📊 Pixel similarity: {pixel_similarity:.4f}")
        # print(f"📊 Histogram similarity: {histogram_similarity:.4f}")
        # print(f"📊 Edge similarity: {edge_similarity:.4f}")
        # print(f"📊 Combined similarity: {combined_similarity:.4f} (threshold: {similarity_threshold})")
        print(f"📊 Changed pixels: {changed_pixels}/{total_pixels} ({100*changed_pixels/total_pixels:.2f}%)")
        
        return combined_similarity >= similarity_threshold
        
    except Exception as e:
        print(f"✗ Error comparing images: {e}")
        return False

def handle_new_listing(page_name: str, topleft: Tuple[int, int] = (0,0), bottomright: Tuple[int, int] = (0,0),
                       listing_top_left: Tuple[int, int] = (0,0), listing_bottom_right: Tuple[int, int] = (0,0)):
    """Handle detection of a new listing for a specific page"""
    # play a loud sound (we're on popos)
    alert_file = os.path.join(get_page_folder(page_name), "alert.mp3")
    if not os.path.exists(alert_file):
        # Fallback to global alert file
        alert_file = "media/alert.mp3"
    
    if os.path.exists(alert_file):
        playsound.playsound(alert_file)
    else:
        print("🔔 ALERT: New listing detected (no sound file found)!")
    
    # click on the middle of the screenshot area
    mid_x = (topleft[0] + bottomright[0]) // 2
    mid_y = (topleft[1] + bottomright[1]) // 2
    pyautogui.click(mid_x, mid_y)
    
    # copy the link of the page (ctrl+l, ctrl+c, esc, esc)
    pyautogui.hotkey('ctrl', 'l')
    time.sleep(0.1)
    pyautogui.hotkey('ctrl', 'c')
    time.sleep(0.1)
    pyautogui.press('esc')
    time.sleep(0.1)
    pyautogui.press('esc')
    print("🔗 Link copied to clipboard!")
    
    # take screenshot of the listing area
    listing_screenshot = take_screenshot_area(
        listing_top_left[0], listing_top_left[1],
        listing_bottom_right[0] - listing_top_left[0],
        listing_bottom_right[1] - listing_top_left[1]
    )
    # use ocr to read the price and title (if possible)
    # Perform OCR on the listing screenshot
    try:
        if listing_screenshot is not None:
            # Save the listing screenshot for reference
            listing_screenshot_path = os.path.join(get_page_folder(page_name), f"listing_{int(time.time())}.png")
            cv2.imwrite(listing_screenshot_path, listing_screenshot)
            
            # Convert the screenshot to grayscale for better OCR results
            gray_listing = cv2.cvtColor(listing_screenshot, cv2.COLOR_BGR2GRAY)
            
            # Use pytesseract to extract text
            ocr_result = image_to_string(gray_listing, lang='fra')
            print("📋 OCR Result:")
            print(ocr_result)
            
            # Save OCR result to file
            ocr_file = os.path.join(get_page_folder(page_name), f"ocr_{int(time.time())}.txt")
            with open(ocr_file, 'w', encoding='utf-8') as f:
                f.write(f"Page: {page_name}\n")
                f.write(f"Timestamp: {time.ctime()}\n")
                f.write(f"OCR Result:\n{ocr_result}\n")
        else:
            print("✗ Failed to capture listing screenshot for OCR")
    except Exception as e:
        print(f"✗ Error during OCR: {e}")
    
    
    
    # send a notification to my phone via telegram
    
    

def main(page_name: str):
    """Main monitoring loop for a specific page"""
    
    config = load_config(page_name)
    if not config:
        print(f"❌ No configuration found for page '{page_name}'!")
        print(f"Run with --setup to configure the monitor first:")
        print(f"   python refresh_monitor.py -p {page_name} --setup")
        return
    
    refresh_pos, mp_screenshot_area, listing_screenshot_area = config
    SCREENSHOT_X, SCREENSHOT_Y, SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT = mp_screenshot_area
    LISTING_X, LISTING_Y, LISTING_WIDTH, LISTING_HEIGHT = listing_screenshot_area
    
    SIMILARITY_THRESHOLD = 0.99  # How similar images need to be (0.0 to 1.0)
    TEMP_IMAGE_PATH = get_temp_image_path(page_name)
    
    print(f"� Starting monitor for page: {page_name}")
    print(f"� Page folder: {get_page_folder(page_name)}")
    
    cycle_count = 0
    
    try:
        while True:
            cycle_count += 1
            print(f"🔄 Cycle #{cycle_count} [{page_name}]")
            
            # Step 1: Click refresh button
            if not find_and_click_refresh(refresh_pos):
                print("⚠️  Failed to refresh, continuing anyway...")
            time.sleep(5)
            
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
                if are_images_similar(current_screenshot, TEMP_IMAGE_PATH, SIMILARITY_THRESHOLD):
                    print("✅ SIMILAR - No new listings detected")
                else:
                    print("🆕 DISSIMILAR - Possible new listing detected!")
                    handle_new_listing(
                        page_name,
                        (SCREENSHOT_X, SCREENSHOT_Y),
                        (SCREENSHOT_X + SCREENSHOT_WIDTH, SCREENSHOT_Y + SCREENSHOT_HEIGHT),
                        (LISTING_X, LISTING_Y),
                        (LISTING_X + LISTING_WIDTH, LISTING_Y + LISTING_HEIGHT)
                    )
                
                # Save current screenshot as new temp.png
                cv2.imwrite(TEMP_IMAGE_PATH, current_screenshot)
            
            # Wait for next cycle (25-35 seconds with random variation)
            wait_time = max(7, 20 + sum(np.random.normal(0, 3) for _ in range(10)) / 10 + np.random.uniform(-5, 5))
            print(f"😴 Waiting {wait_time:.1f} seconds until next check...")
            print("-" * 50)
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
                refresh_pos, mp_screenshot_area, listing_screenshot_area = config
                SCREENSHOT_X, SCREENSHOT_Y, SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT = mp_screenshot_area
                LISTING_X, LISTING_Y, LISTING_WIDTH, LISTING_HEIGHT = listing_screenshot_area
                handle_new_listing(
                    page_name,
                    (SCREENSHOT_X, SCREENSHOT_Y),
                    (SCREENSHOT_X + SCREENSHOT_WIDTH, SCREENSHOT_Y + SCREENSHOT_HEIGHT),
                    (LISTING_X, LISTING_Y),
                    (LISTING_X + LISTING_WIDTH, LISTING_Y + LISTING_HEIGHT)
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
                print(f"✅ Configuration found for page '{page_name}'. Starting monitor...")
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