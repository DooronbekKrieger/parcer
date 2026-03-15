import os
import re
import urllib.request
import urllib.error
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor

BASE_URL = "https://taider.kg"
START_URL = "https://taider.kg/ru"
SAVE_DIR = "dataset"

def get_page_source(url, retries=5):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7'
    }
    
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as response:
                if response.status == 200:
                    return response.read().decode('utf-8', errors='ignore')
                else:
                    print(f"[-] Error fetching {url}: {response.status}")
        except urllib.error.HTTPError as e:
            print(f"[-] HTTP Error {e.code} for {url}")
            if e.code == 404:
                break
        except Exception as e:
            print(f"[!] Attempt {attempt+1}/{retries} failed for {url}: {e}")
            time.sleep(2 ** attempt)  # Exponential backoff
            
    return None

def download_image(img_url, save_path, retries=3):
    if os.path.exists(save_path):
        return
        
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
        'Referer': BASE_URL
    }
    
    for attempt in range(retries):
        try:
            req = urllib.request.Request(img_url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as response:
                if response.status == 200:
                    with open(save_path, "wb") as f:
                        f.write(response.read())
                    print(f"[+] Downloaded: {save_path}")
                    return
        except Exception as e:
            time.sleep(1)
            
    print(f"[-] Failed to download image after {retries} attempts: {img_url}")

def process_car_page(car_url, brand, car_id, executor):
    html = get_page_source(car_url)
    if not html:
        return

    soup = BeautifulSoup(html, "html.parser")
    
    images = []
    gallery_imgs = soup.select('.fotorama img, .gallery img, .slider img, .car-photos img, article img, picture source, .carousel img')
    
    if not gallery_imgs:
        gallery_imgs = soup.find_all('img')

    for img in gallery_imgs:
        src = img.get('src') or img.get('data-src') or img.get('srcset')
        if src:
            if ',' in src:
                src = src.split(',')[0].split(' ')[0]
            if src.startswith('/'):
                src = urljoin(BASE_URL, src)
                
            lower_src = src.lower()
            if 'logo' not in lower_src and 'icon' not in lower_src and 'avatar' not in lower_src and 'default' not in lower_src:
                if 'user_cars' in lower_src or 'uploads' in lower_src or lower_src.endswith(('.jpg', '.jpeg', '.png', '.webp')) or 'media' in lower_src:
                    if src not in images:
                        images.append(src)

    if not images:
        print(f"[-] No valid car photos found for {car_url}")
        return

    car_dir = os.path.join(SAVE_DIR, brand, car_id)
    os.makedirs(car_dir, exist_ok=True)

    print(f"[*] Found {len(images)} images for {car_url}, starting download...")

    futures = []
    for idx, img_url in enumerate(images):
        ext = img_url.split('.')[-1]
        if '?' in ext:
            ext = ext.split('?')[0]
        if len(ext) > 4 or not ext.isalnum():
            ext = 'jpg'
        
        filename = f"{idx + 1}.{ext}"
        save_path = os.path.join(car_dir, filename)
        futures.append(executor.submit(download_image, img_url, save_path))

    for f in futures:
        f.result()

def process_brand(brand, executor):
    brand_url = f"{BASE_URL}/ru/bishkek/avtomobili/{brand}"
    print(f"\n[*] Fetching car list for brand: {brand} -> {brand_url}")
    
    html = get_page_source(brand_url)
    if not html:
        return

    soup = BeautifulSoup(html, "html.parser")
    
    car_links = set()
    for a in soup.find_all('a', href=True):
        href = a['href']
        if '/ru/bishkek/s-probegom/' in href or '/ru/bishkek/novye/' in href:
            full_url = urljoin(BASE_URL, href)
            car_links.add(full_url)
    
    print(f"[+] Found {len(car_links)} cars for brand {brand}")
    
    for car_url in car_links:
        car_id = car_url.rstrip('/').split('/')[-1]
        process_car_page(car_url, brand, car_id, executor)


def main():
    os.makedirs(SAVE_DIR, exist_ok=True)
    
    print(f"[*] Fetching main page {START_URL} to find car brands...")
    html = get_page_source(START_URL)
    if not html:
        print("[-] Failed to get main page")
        return
        
    soup = BeautifulSoup(html, 'html.parser')
    
    brands = set()
    for a in soup.find_all('a', href=True):
        href = a['href']
        match = re.match(r'^/ru/bishkek/avtomobili/([^/]+)/?$', href)
        if match:
            brands.add(match.group(1))
                
    print(f"[+] Found {len(brands)} brands on the main page.")
    if not brands:
        print("[-] No brands found, parsing may be broken.")
        return
        
    with ThreadPoolExecutor(max_workers=5) as executor:
        for brand in brands:
            process_brand(brand, executor)
            
    print("\n[+] Dataset scraping completed!")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[!] Script interrupted by user as requested.")
