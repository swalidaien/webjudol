from flask import Flask, request, jsonify
from flask_cors import CORS
import tensorflow as tf
from tensorflow.keras.preprocessing.sequence import pad_sequences
import cv2, tempfile, easyocr, pickle, os
import requests
from bs4 import BeautifulSoup
import urllib.parse
import re
import numpy as np
from urllib.parse import urlparse
import time
import urllib3
import json

# Disable SSL warnings untuk menghindari error SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(_name_)
CORS(app)

# ====== Load model ======
MODEL_PATH = os.path.abspath("rnn_model.h5")
model = tf.keras.models.load_model(MODEL_PATH)

# ====== Load tokenizer ======
TOKENIZER_PATH = os.path.abspath("tokenizer.pkl")
with open(TOKENIZER_PATH, 'rb') as f:
    tokenizer = pickle.load(f)

MAX_SEQUENCE_LENGTH = 100 

# ====== Init EasyOCR - DIPERBAIKI untuk performa ======
try:
    reader = easyocr.Reader(['id', 'en'], gpu=False)  # Non-GPU untuk kompatibilitas
    print("EasyOCR berhasil diinisialisasi")
except Exception as e:
    print(f"Error inisialisasi EasyOCR: {e}")
    reader = None

# ====== Preprocess Text Function ======
def preprocess_text(text):
    sequence = tokenizer.texts_to_sequences([text])
    padded = pad_sequences(sequence, maxlen=MAX_SEQUENCE_LENGTH, padding="post", truncating="post")
    return padded

@app.route('/', methods=['GET'])
def index():
    return "Running"

# ====== Fungsi untuk ekstrak meta tags dari HTML ======
def extract_meta_tags(html_content):
    """Ekstrak meta tags penting dari HTML content"""
    soup = BeautifulSoup(html_content, 'html.parser')
    
    meta_data = {
        'title': '',
        'description': '',
        'keywords': '',
        'og_title': '',
        'og_description': '',
        'og_type': '',
        'og_site_name': ''
    }
    
    # Extract title
    title_tag = soup.find('title')
    if title_tag:
        meta_data['title'] = title_tag.get_text().strip()
    
    # Extract meta description
    meta_desc = soup.find('meta', attrs={'name': 'description'})
    if meta_desc:
        meta_data['description'] = meta_desc.get('content', '').strip()
    
    # Extract meta keywords
    meta_keywords = soup.find('meta', attrs={'name': 'keywords'})
    if meta_keywords:
        meta_data['keywords'] = meta_keywords.get('content', '').strip()
    
    # Extract Open Graph tags
    og_title = soup.find('meta', property='og:title')
    if og_title:
        meta_data['og_title'] = og_title.get('content', '').strip()
    
    og_desc = soup.find('meta', property='og:description')
    if og_desc:
        meta_data['og_description'] = og_desc.get('content', '').strip()
    
    og_type = soup.find('meta', property='og:type')
    if og_type:
        meta_data['og_type'] = og_type.get('content', '').strip()
    
    og_site = soup.find('meta', property='og:site_name')
    if og_site:
        meta_data['og_site_name'] = og_site.get('content', '').strip()
    
    return meta_data

# ====== Fungsi untuk deteksi judi berdasarkan meta tags ======
def detect_gambling_from_meta(meta_data):
    """Deteksi judi online berdasarkan meta tags dengan precision tinggi"""
    
    # Gabungkan semua meta content untuk analisis
    meta_text = ' '.join([
        meta_data['title'],
        meta_data['description'], 
        meta_data['keywords'],
        meta_data['og_title'],
        meta_data['og_description']
    ]).lower()
    
    # Jika meta tags kosong atau sangat sedikit, return non-gambling
    if len(meta_text.strip()) < 10:
        return False, 0.0, []
    
    # Daftar kata kunci judi yang HANYA muncul di meta tags situs judi
    gambling_meta_keywords = [
        # Kata kunci yang sangat spesifik untuk meta tags situs judi
        'judi online', 'slot online', 'poker online', 'togel online',
        'casino online', 'taruhan online', 'situs judi', 'agen slot',
        'sbobet', 'maxbet', 'idnpoker', 'slot gacor', 'bonus new member',
        'judi deposit pulsa', 'sabung ayam online', 'live casino',
        'sportsbook', 'bandar judi', 'agen casino', 'jackpot slot',
        'rtp slot', 'pragmatic play', 'pg soft', 'deposit judi',
        'withdraw judi', 'freebet', 'bonus deposit', 'judi bola',
        'bandar bola', 'mix parlay', 'live betting', 'casino live',
        'baccarat online', 'roulette online', 'sicbo online',
        'mesin slot', 'game slot', 'playtech', 'microgaming',
        'spadegaming', 'habanero', 'joker123', 'kingmaker'
    ]
    
    found_keywords = []
    
    for keyword in gambling_meta_keywords:
        pattern = r'\b' + re.escape(keyword.lower()) + r'\b'
        if re.search(pattern, meta_text):
            found_keywords.append(keyword)
    
    # Hitung confidence berdasarkan jumlah keyword yang ditemukan
    keyword_count = len(found_keywords)
    if keyword_count == 0:
        return False, 0.0, []
    elif keyword_count == 1:
        return True, 0.8, found_keywords  # Confidence tinggi untuk 1 keyword
    elif keyword_count == 2:
        return True, 0.92, found_keywords  # Confidence sangat tinggi untuk 2 keyword
    else:
        return True, 0.98, found_keywords  # Confidence hampir pasti untuk 3+ keyword

# ====== Endpoint untuk mengambil konten web dengan fokus meta tags ======
@app.route('/api/fetch-webpage', methods=['GET'])
def fetch_webpage():
    url = request.args.get('url')
    if not url:
        return jsonify({'success': False, 'error': 'URL tidak boleh kosong'}), 400
    
    try:
        # Validasi dan normalisasi URL
        parsed_url = urlparse(url)
        if not parsed_url.scheme:
            url = 'https://' + url
            parsed_url = urlparse(url)
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,/;q=0.8',
            'Accept-Language': 'id,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Cache-Control': 'no-cache',
            'Referer': 'https://www.google.com/'
        }
        
        response = requests.get(url, headers=headers, timeout=20, verify=False)
        response.raise_for_status()
        
        # Cek jika halaman memblokir akses
        content_lower = response.text.lower()
        blocked_indicators = [
            'enable javascript', 'enable cookies', 'just a moment', 
            'cloudflare', 'access denied', 'captcha', 'security check',
            'ddos protection', 'please enable javascript', 'checking your browser',
            'you are being redirected', 'verifying you are human'
        ]
        
        is_blocked = any(indicator in content_lower for indicator in blocked_indicators)
        if is_blocked:
            return jsonify({
                'success': False, 
                'error': 'Halaman memblokir akses otomatis (JavaScript/CAPTCHA required)'
            }), 403
        
        # Extract meta tags terlebih dahulu - INI YANG UTAMA
        meta_data = extract_meta_tags(response.text)
        
        # Deteksi judi berdasarkan meta tags
        is_gambling, meta_confidence, meta_keywords = detect_gambling_from_meta(meta_data)
        
        # Parse HTML dan ekstrak teks lengkap hanya jika diperlukan
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Hapus element yang tidak diinginkan
        for element in soup(["script", "style", "nav", "header", "footer", "aside", "iframe", "noscript", "form"]):
            element.decompose()
        
        # Hapus element dengan class tertentu
        unwanted_classes = ['navbar', 'header', 'footer', 'sidebar', 'ads', 'advertisement', 
                           'ad', 'popup', 'modal', 'comments', 'social-share', 'share-buttons']
        for class_name in unwanted_classes:
            for element in soup.find_all(class_=class_name):
                element.decompose()
        
        # Cari konten utama
        main_content = soup.find(['main', 'article', 'div.content', 'div.main', 'div.post-content', '#content'])
        if main_content:
            text = main_content.get_text()
        else:
            # Fallback ke body
            text = soup.get_text()
        
        # Bersihkan teks
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        full_text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Validasi hasil
        if len(full_text.strip()) < 50:
            return jsonify({
                'success': False,
                'error': 'Konten halaman terlalu sedikit atau tidak dapat diakses'
            }), 400
        
        return jsonify({
            'success': True,
            'content': full_text,
            'meta_data': meta_data,
            'is_gambling': is_gambling,
            'meta_confidence': meta_confidence,
            'gambling_keywords': meta_keywords,
            'detection_method': 'meta_tags_analysis',
            'url': url,
            'content_length': len(full_text)
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({'success': False, 'error': f'Gagal mengambil halaman web: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': f'Error: {str(e)}'}), 400

# ====== Endpoint untuk deteksi web yang cerdas ======
@app.route('/api/detect-web', methods=['POST'])
def detect_web():
    data = request.get_json()
    url = data.get('url', '')
    
    if not url:
        return jsonify({'error': 'URL tidak boleh kosong'}), 400
    
    try:
        # Validasi URL
        parsed_url = urlparse(url)
        if not parsed_url.scheme:
            url = 'https://' + url
        
        # Ambil konten web
        response = requests.get(url, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }, timeout=20, verify=False)
        response.raise_for_status()
        
        # Extract meta tags
        meta_data = extract_meta_tags(response.text)
        
        # Deteksi judi berdasarkan meta tags - INI YANG UTAMA
        is_gambling, meta_confidence, meta_keywords = detect_gambling_from_meta(meta_data)
        
        # JIKA TIDAK ADA INDIKASI JUDI DI META TAGS, LANGSUNG RETURN NON-GAMBLING
        if not is_gambling:
            return jsonify({
                'status': 'Tidak Terindikasi Iklan Judi',
                'confidence': '0.00%',
                'raw_confidence': 0.0,
                'gambling_keywords': [],
                'keyword_count': 0,
                'meta_data': meta_data,
                'detection_method': 'meta_tags_analysis',
                'reason': 'Tidak ditemukan kata kunci judi dalam meta tags website',
                'source_url': url
            })
        
        # JIKA TERDETEKSI JUDI DI META TAGS, baru analisis konten lengkap dengan model
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Hapus element yang tidak diinginkan
        for element in soup(["script", "style", "nav", "header", "footer", "aside", "iframe", "noscript", "form"]):
            element.decompose()
        
        # Ekstrak teks utama
        main_content = soup.find(['main', 'article', 'div.content', 'div.main', 'div.post-content', '#content'])
        if main_content:
            text = main_content.get_text()
        else:
            text = soup.get_text()
        
        # Bersihkan teks
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        clean_text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Gunakan model untuk analisis konten lengkap (sebagai konfirmasi tambahan)
        processed = preprocess_text(clean_text)
        prediction = model.predict(processed, verbose=0)[0][0]
        
        # Gabungkan confidence dari meta tags dan model, prioritaskan meta tags
        combined_confidence = max(meta_confidence, float(prediction))
        
        # Tentukan status akhir - utamakan hasil meta tags analysis
        final_status = 'Terdeteksi Iklan Judi' if meta_confidence > 0.5 else 'Tidak Terindikasi Iklan Judi'
        
        return jsonify({
            'status': final_status,
            'confidence': f'{combined_confidence * 100:.2f}%',
            'raw_confidence': float(combined_confidence),
            'gambling_keywords': meta_keywords,
            'keyword_count': len(meta_keywords),
            'meta_data': meta_data,
            'content_preview': clean_text[:1000] + ('...' if len(clean_text) > 1000 else ''),
            'content_length': len(clean_text),
            'detection_method': 'meta_tags_analysis',
            'source_url': url,
            'meta_confidence': meta_confidence,
            'model_confidence': float(prediction)
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'Gagal mengambil halaman web: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'error': f'Error: {str(e)}'}), 400

# ====== Endpoint Simple Proxy ======
@app.route('/api/simple-proxy', methods=['GET'])
def simple_proxy():
    url = request.args.get('url')
    if not url:
        return jsonify({'error': 'URL tidak boleh kosong'}), 400
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,/;q=0.8',
            'Accept-Language': 'id,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        response = requests.get(url, headers=headers, timeout=20, verify=False)
        response.raise_for_status()
        
        return jsonify({
            'content': response.text,
            'status_code': response.status_code
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'Gagal mengambil halaman: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'error': f'Error: {str(e)}'}), 400

# ====== Endpoint untuk Google Cache ======
@app.route('/api/google-cache', methods=['GET'])
def google_cache():
    url = request.args.get('url')
    if not url:
        return jsonify({'error': 'URL tidak boleh kosong'}), 400
    
    try:
        cache_url = f'https://webcache.googleusercontent.com/search?q=cache:{urllib.parse.quote(url)}&strip=1&vwsrc=0'
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,/;q=0.8',
        }
        
        response = requests.get(cache_url, headers=headers, timeout=25, verify=False)
        response.raise_for_status()
        
        # Parse konten dari Google Cache
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Hapus header Google Cache
        for element in soup.find_all(['script', 'style', 'div']):
            if element.get('id') in ['google-cache-hdr', 'google-cache-footer']:
                element.decompose()
            if element.get('class') and any('gcr-published-by' in cls for cls in element.get('class', [])):
                element.decompose()
        
        text = soup.get_text()
        
        # Bersihkan teks
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Hapus teks Google Cache yang tidak diperlukan
        google_texts = [
            'This is Google\'s cache of',
            'It is a snapshot of the page as it appeared on',
            'The current page could have changed in the meantime',
            'Learn more',
            'Full version',
            'Text-only version',
            'View source'
        ]
        
        for google_text in google_texts:
            text = text.replace(google_text, '')
        
        if len(text.strip()) < 50:
            return jsonify({'error': 'Konten Google Cache terlalu sedikit'}), 400
        
        return jsonify({
            'content': text,
            'cache_url': cache_url,
            'content_length': len(text)
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'Gagal mengakses Google Cache: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'error': f'Error: {str(e)}'}), 400

# ====== Endpoint untuk Textise API ======
@app.route('/api/textise', methods=['GET'])
def textise_api():
    url = request.args.get('url')
    if not url:
        return jsonify({'error': 'URL tidak boleh kosong'}), 400
    
    try:
        # Gunakan Jina AI Reader sebagai textise alternative
        textise_url = f'https://r.jina.ai/{urllib.parse.quote(url)}'
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/plain, /',
            'Accept-Encoding': 'gzip, deflate, br',
        }
        
        response = requests.get(textise_url, headers=headers, timeout=30, verify=False)
        response.raise_for_status()
        
        content = response.text.strip()
        
        if len(content) < 50:
            return jsonify({'error': 'Konten Textise terlalu sedikit'}), 400
        
        return jsonify({
            'content': content,
            'content_length': len(content)
        })
        
    except requests.exceptions.RequestException as e:
        return jsonify({'error': f'Gagal mengakses Textise API: {str(e)}'}), 400
    except Exception as e:
        return jsonify({'error': f'Error: {str(e)}'}), 400

# ====== Fungsi untuk ekstrak kata kunci judi - DIPERBAIKI untuk hindari false positive ======
def extract_gambling_keywords(text, prediction):
    if prediction < 0.1 or not text or not isinstance(text, str):
        return []
    
    # Daftar kata kunci judi online yang lebih spesifik
    gambling_keywords = [
        # Kata kunci dasar judi online - hanya yang spesifik
        'judi online', 'perjudian online', 'judi daring', 'perjudian daring',
        'kasino online', 'casino online', 'taruhan online', 'pertaruhan online',
        
        # Slot online - spesifik
        'slot online', 'slot88', 'slothoki', 'slot gacor', 'slot maxwin',
        'slot pragmatic', 'slot pgsoft', 'slot joker', 'slot habanero',
        'slot spadegaming', 'slot microgaming', 'slot playtech', 'slot yggdrasil',
        'slot rtp', 'slot bocoran', 'slot gampang menang', 'slot jackpot',
        
        # Poker online - spesifik
        'poker online', 'idnpoker', 'idn poker', 'pkv games', 'pkvgames',
        'dominoqq online', 'domino online', 'bandarq online', 'ceme online',
        'capsa online', 'qiuqiu online',
        
        # Togel online - spesifik
        'togel online', 'toto online', 'lotre online',
        
        # Sports betting online - spesifik
        'sbobet', 'maxbet', 'cmd368', 'bet365', '188bet', 'betway', 'dafabet',
        '1xbet', 'melbet', 'parimatch', 'fun88', 'pinnacle', 'sportsbook online',
        
        # Sabung ayam online - spesifik
        'sabung ayam online', 'sv388', 'sv388 online',
        
        # Transaksi finansial judi online - spesifik
        'deposit judi', 'deposit slot', 'wd judi', 'withdraw judi', 'tarik dana judi',
        'depo slot', 'wd cepat slot', 'wd instan judi', 'auto wd slot',
        'top up saldo judi', 'isi saldo slot', 'payout cepat judi',
        
        # Bonus dan promosi judi online - spesifik
        'bonus new member', 'bonus deposit pertama', 'welcome bonus judi',
        'freebet slot', 'free spin slot', 'freespin judi', 'gratis spin slot',
        'cashback judi', 'rollingan slot', 'rollingan harian judi',
        'referral judi', 'komisi judi', 'bonus 100% judi',
        'bonus harian judi', 'bonus mingguan slot', 'bonus deposit judi',
        'bonus cashback slot',
        
        # Jackpot dan kemenangan judi online - spesifik
        'jackpot slot', 'jackpot judi', 'jp slot', 'maxwin slot', 'winrate slot',
        'menang judi', 'kemenangan slot', 'hasil taruhan online', 'untung judi',
        'profit slot', 'modal kecil judi', 'modal receh slot', 'auto gacor slot',
        
        # RTP dan bocoran judi online - spesifik
        'rtp slot', 'rtp live slot', 'rtp tinggi slot', 'bocoran slot gacor',
        'info slot gacor', 'pola slot', 'gacor hari ini', 'polanya hari ini',
        'game slot gacor', 'slot bocor', 'slot bocoran', 'slot jp',
        'jp hari ini', 'slot maxwin', 'slot jackpot besar', 'rtp pragmatic',
        
        # Provider game judi online - spesifik
        'pragmatic play', 'pragmatic slot', 'pg soft', 'pg slot', 'joker gaming',
        'habanero slot', 'spade gaming', 'playtech slot', 'microgaming slot',
        'yggdrasil slot', 'netent slot', 'idnplay poker', 'ion casino',
        
        # Situs dan platform judi online - spesifik
        'situs judi online', 'agen judi online', 'bandar judi online',
        'situs slot online', 'agen slot online', 'bandar slot online',
        'situs casino online', 'agen casino online', 'situs poker online',
        'agen poker online', 'situs togel online', 'agen togel online',
        'link slot', 'link alternatif judi', 'link judi online',
        'daftar slot online', 'login slot online', 'register judi online',
        'akun pro judi', 'akun vip slot',
        
        # Pembayaran judi online - spesifik
        'judi deposit pulsa', 'slot deposit dana', 'slot ovo', 'slot gopay',
        'deposit via pulsa judi', 'deposit via ewallet slot',
        'deposit tanpa potongan judi', 'judi uang asli', 'slot uang asli',
        
        # Aktivitas bermain judi online - spesifik
        'main slot online', 'main poker online', 'main domino online',
        'main togel online', 'bermain judi online', 'bermain slot online',
        'bermain casino online'
    ]
    
    found_keywords = []
    text_lower = text.lower()
    
    # Filter untuk menghindari false positive pada teks umum
    safe_indicators = [
        'cookie', 'cookies', 'policy', 'privacy', 'terms', 'service',
        'settings', 'necessary', 'security', 'functionalities',
        'deepseek', 'chat', 'ai', 'assistant', 'model', 'neural',
        'machine learning', 'artificial intelligence',
        'universitas', 'akademik', 'siska', 'binadarma', 'kampus', 'merdeka'
    ]
    
    # Jika teks mengandung banyak safe indicators, skip detection
    safe_count = sum(1 for indicator in safe_indicators if indicator in text_lower)
    if safe_count >= 2:  # Jika ada 2+ safe indicators, kemungkinan bukan judi
        return []
    
    # Cari setiap keyword dalam teks dengan exact match dan context checking
    for keyword in gambling_keywords:
        keyword_lower = keyword.lower()
        pattern = r'\b' + re.escape(keyword_lower) + r'\b'
        
        if re.search(pattern, text_lower):
            # Additional context checking untuk hindari false positive
            if keyword_lower == 'slot':
                # Skip jika 'slot' muncul dalam konteks non-judi
                if any(ctx in text_lower for ctx in ['time slot', 'parking slot', 'memory slot', 'expansion slot']):
                    continue
            
            found_keywords.append(keyword)
    
    return list(set(found_keywords))

# ====== Endpoint untuk teks langsung ======
@app.route('/api/detect-text', methods=['POST'])
def detect_text():
    data = request.get_json()
    text = data.get('text', '')

    if not text:
        return jsonify({'error': 'Text tidak boleh kosong'}), 400

    processed = preprocess_text(text)
    prediction = model.predict(processed, verbose=0)[0][0]

    # Ekstrak kata kunci judi
    gambling_keywords = extract_gambling_keywords(text, prediction)

    result = {
        'status': 'Terdeteksi Iklan Judi' if prediction > 0.5 else 'Tidak Terindikasi Iklan Judi',
        'confidence': f'{prediction * 100:.2f}%',
        'raw_confidence': float(prediction),
        'gambling_keywords': gambling_keywords,
        'keyword_count': len(gambling_keywords),
        'text_length': len(text)
    }

    return jsonify(result)

# ====== Endpoint untuk gambar dengan OCR ======
@app.route('/api/detect-image', methods=['POST'])
def detect_image():
    if reader is None:
        return jsonify({'error': 'OCR engine tidak tersedia'}), 500
        
    if 'image' not in request.files:
        return jsonify({'error': 'File gambar tidak ditemukan'}), 400

    image_file = request.files['image']
    
    try:
        image_bytes = image_file.read()
        
        # OCR menggunakan easyocr
        ocr_result = reader.readtext(image_bytes, detail=0)
        extracted_text = ' '.join(ocr_result)

        if not extracted_text.strip():
            return jsonify({
                'error': 'Teks tidak ditemukan di dalam gambar',
                'ocr_text': '',
                'status': 'Tidak Terindikasi Iklan Judi',
                'confidence': '0.00%',
                'raw_confidence': 0.0,
                'gambling_keywords': [],
                'keyword_count': 0
            }), 200

        # Prediksi
        processed = preprocess_text(extracted_text)
        prediction = model.predict(processed, verbose=0)[0][0]

        # Ekstrak kata kunci judi
        gambling_keywords = extract_gambling_keywords(extracted_text, prediction)

        result = {
            'ocr_text': extracted_text,
            'status': 'Terdeteksi Iklan Judi' if prediction > 0.5 else 'Tidak Terindikasi Iklan Judi',
            'confidence': f'{prediction * 100:.2f}%',
            'raw_confidence': float(prediction),
            'gambling_keywords': gambling_keywords,
            'keyword_count': len(gambling_keywords),
            'text_length': len(extracted_text)
        }

        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': f'Error processing image: {str(e)}'}), 500

# ====== Endpoint untuk video - DIPERBAIKI untuk OCR yang lebih baik ======
@app.route('/api/detect-video', methods=['POST'])
def detect_video():
    if reader is None:
        return jsonify({'error': 'OCR engine tidak tersedia'}), 500
        
    file = request.files.get('video')
    if not file:
        return jsonify({'error': 'No video uploaded'}), 400

    # Simpan video sementara
    with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as temp_video:
        file.save(temp_video.name)
        video_path = temp_video.name

    cap = cv2.VideoCapture(video_path)
    frame_count = 0
    detected = False
    final_prediction = 0.0
    all_keywords = []
    all_ocr_texts = []
    combined_ocr_text = ""
    max_frames = 30  # Reduced for faster processing
    frame_interval = 3  # Process every 3rd frame

    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        print(f"Processing video: {total_frames} frames, {fps} fps")
        
        while cap.isOpened() and frame_count < max_frames:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_count % frame_interval == 0: 
                try:
                    # Preprocess frame untuk meningkatkan OCR
                    # Convert to grayscale
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    
                    # Apply Gaussian blur to reduce noise
                    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
                    
                    # Resize frame untuk mempercepat OCR tapi tetap readable
                    height, width = blurred.shape
                    if width > 800:
                        scale = 800 / width
                        new_width = 800
                        new_height = int(height * scale)
                        resized = cv2.resize(blurred, (new_width, new_height))
                    else:
                        resized = blurred
                    
                    # Save processed frame
                    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_frame:
                        frame_path = temp_frame.name
                        cv2.imwrite(frame_path, resized)

                    # OCR dengan parameter yang dioptimalkan untuk video
                    ocr_result = reader.readtext(
                        frame_path, 
                        detail=0,
                        paragraph=True,
                        min_size=20,  # Increased minimum text size
                        text_threshold=0.6,  # Adjusted threshold
                        low_text=0.4,
                        link_threshold=0.4,
                        canvas_size=1600  # Larger canvas for better detection
                    )
                    os.remove(frame_path)

                    combined_text = ' '.join(ocr_result)
                    if combined_text.strip():
                        all_ocr_texts.append(combined_text)
                        print(f"Frame {frame_count}: Found {len(combined_text)} characters")
                        
                        # Prediksi untuk frame ini
                        processed = preprocess_text(combined_text)
                        prediction = model.predict(processed, verbose=0)[0][0]
                        final_prediction = max(final_prediction, prediction)

                        # Ekstrak kata kunci untuk frame ini
                        frame_keywords = extract_gambling_keywords(combined_text, prediction)
                        all_keywords.extend(frame_keywords)

                        if prediction > 0.5:
                            detected = True

                except Exception as e:
                    print(f"Error processing frame {frame_count}: {e}")
                    if os.path.exists(frame_path):
                        os.remove(frame_path)

            frame_count += 1
            
    except Exception as e:
        print(f"Error processing video: {e}")
        return jsonify({'error': f'Error processing video: {str(e)}'}), 500
    finally:
        cap.release()
        if os.path.exists(video_path):
            os.remove(video_path)

    # Gabungkan semua teks OCR untuk analisis komprehensif
    if all_ocr_texts:
        combined_ocr_text = ' '.join(all_ocr_texts)
        print(f"Total OCR characters: {len(combined_ocr_text)}")
        
        # Analisis teks gabungan untuk mendapatkan kata kunci yang lebih akurat
        if combined_ocr_text.strip():
            comprehensive_keywords = extract_gambling_keywords(combined_ocr_text, final_prediction)
            all_keywords.extend(comprehensive_keywords)
            
            # Jika belum ada prediksi, lakukan prediksi pada teks gabungan
            if final_prediction == 0.0:
                processed = preprocess_text(combined_ocr_text)
                final_prediction = model.predict(processed, verbose=0)[0][0]

    # Hapus duplikat kata kunci
    unique_keywords = list(set(all_keywords))

    return jsonify({
        'status': 'Terdeteksi Iklan Judi' if detected or final_prediction > 0.5 else 'Tidak Terindikasi Iklan Judi',
        'confidence': f'{final_prediction * 100:.2f}%',
        'raw_confidence': float(final_prediction),
        'gambling_keywords': unique_keywords,
        'keyword_count': len(unique_keywords),
        'combined_ocr_text': combined_ocr_text,
        'total_ocr_characters': len(combined_ocr_text),
        'frames_processed': frame_count,
        'text_frames_found': len(all_ocr_texts)
    })

# ====== Health Check Endpoint ======
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'model_loaded': model is not None,
        'ocr_ready': reader is not None,
        'timestamp': time.time()
    })

if _name_ == '_main_':
    app.run(debug=True, port=5000, host='0.0.0.0')