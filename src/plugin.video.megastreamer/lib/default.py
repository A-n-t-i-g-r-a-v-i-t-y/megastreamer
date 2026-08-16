import json
import os
import re
import struct
import sys
import hashlib
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from megastreamer import get_file_info, init_and_play, init_and_play_private, init_and_play_gdrive, init_and_play_gofile
from megastreamer.mega import MegaClient, MegaSessionExpiredException
from megastreamer.subtitles import find_sidecar_subtitles
from megastreamer.crypto_utils import encrypt_password, decrypt_password
from megastreamer.gdrive import GoogleDriveClient
import socket
import threading
import urllib.parse
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.request


def get_private_subtitle_streams(client, files, video_handle, folder_handle=None):
    subtitle_nodes = find_sidecar_subtitles(files, video_handle)
    streams = []
    progress = None
    if subtitle_nodes:
        progress = xbmcgui.DialogProgress()
        progress.create("MegaStreamer", "Preparing video and subtitles...")
    try:
        total = len(subtitle_nodes)
        for position, node in enumerate(subtitle_nodes, start=1):
            if progress:
                progress.update(
                    int((position - 1) * 100 / total),
                    f"Preparing video and subtitles ({position}/{total})..."
                )
            handle = node["h"]
            link = client.get_download_link(handle, folder_handle=folder_handle)
            streams.append({
                "direct_url": link["g"],
                "key_hex": struct.pack('!4I', *node['k']).hex(),
                "iv_hex": struct.pack('!4I', *node['iv']).hex(),
                "size": link["s"],
                "name": node["a"]["n"],
            })
        if progress:
            progress.update(100, "Starting playback...")
    finally:
        if progress:
            progress.close()
    return streams

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MegaStreamer - Link Transfer</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #0b0f19;
            --card-bg: rgba(17, 24, 39, 0.7);
            --primary: #3b82f6;
            --primary-glow: rgba(59, 130, 246, 0.5);
            --success: #10b981;
            --success-glow: rgba(16, 185, 129, 0.5);
            --border: rgba(255, 255, 255, 0.08);
            --text: #f3f4f6;
            --text-secondary: #9ca3af;
        }
        
        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
            font-family: 'Inter', sans-serif;
            -webkit-tap-highlight-color: transparent;
        }
        
        body {
            background-color: var(--bg-color);
            color: var(--text);
            min-height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 20px;
            background-image: 
                radial-gradient(at 0% 0%, rgba(59, 130, 246, 0.15) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(16, 185, 129, 0.1) 0px, transparent 50%);
        }
        
        .container {
            width: 100%;
            max-width: 500px;
            background: var(--card-bg);
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            border: 1px solid var(--border);
            border-radius: 24px;
            padding: 30px;
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.4);
            animation: fadeIn 0.6s ease-out;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
        
        header {
            text-align: center;
            margin-bottom: 25px;
        }
        
        .logo-icon {
            width: 64px;
            height: 64px;
            background: linear-gradient(135deg, var(--primary), var(--success));
            border-radius: 16px;
            display: flex;
            justify-content: center;
            align-items: center;
            margin: 0 auto 15px;
            box-shadow: 0 8px 24px rgba(59, 130, 246, 0.3);
            animation: pulse 3s infinite;
        }
        
        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.4); }
            70% { box-shadow: 0 0 0 15px rgba(59, 130, 246, 0); }
            100% { box-shadow: 0 0 0 0 rgba(59, 130, 246, 0); }
        }
        
        h1 {
            font-size: 24px;
            font-weight: 700;
            letter-spacing: -0.5px;
            margin-bottom: 5px;
            background: linear-gradient(to right, #ffffff, #9ca3af);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        
        p.subtitle {
            font-size: 14px;
            color: var(--text-secondary);
        }
        
        .textarea-container {
            position: relative;
            margin-bottom: 20px;
        }
        
        textarea {
            width: 100%;
            height: 200px;
            background: rgba(0, 0, 0, 0.2);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 15px;
            color: var(--text);
            font-size: 15px;
            line-height: 1.5;
            resize: none;
            outline: none;
            transition: all 0.3s ease;
        }
        
        textarea:focus {
            border-color: var(--primary);
            box-shadow: 0 0 0 3px var(--primary-glow);
            background: rgba(0, 0, 0, 0.3);
        }
        
        .file-upload-wrapper {
            margin-bottom: 20px;
        }
        
        .file-upload-btn {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
            width: 100%;
            height: 50px;
            background: rgba(255, 255, 255, 0.03);
            border: 1px dashed var(--border);
            border-radius: 16px;
            color: var(--text-secondary);
            font-weight: 500;
            cursor: pointer;
            transition: all 0.3s ease;
        }
        
        .file-upload-btn:hover {
            background: rgba(255, 255, 255, 0.05);
            border-color: var(--primary);
            color: var(--text);
        }
        
        input[type="file"] {
            display: none;
        }
        
        .btn-send {
            width: 100%;
            height: 56px;
            background: linear-gradient(135deg, var(--primary), #2563eb);
            border: none;
            border-radius: 16px;
            color: #ffffff;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            box-shadow: 0 10px 20px rgba(37, 99, 235, 0.2);
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
        }
        
        .btn-send:hover {
            transform: translateY(-2px);
            box-shadow: 0 15px 30px rgba(37, 99, 235, 0.4);
            filter: brightness(1.1);
        }
        
        .btn-send:active {
            transform: translateY(1px);
        }
        
        .toast {
            position: fixed;
            bottom: 30px;
            left: 50%;
            transform: translateX(-50%) translateY(100px);
            background: rgba(16, 185, 129, 0.95);
            color: white;
            padding: 14px 28px;
            border-radius: 50px;
            font-weight: 600;
            box-shadow: 0 10px 25px rgba(16, 185, 129, 0.3);
            transition: transform 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            z-index: 1000;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        
        .toast.show {
            transform: translateX(-50%) translateY(0);
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="logo-icon">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
                    <path d="M18.5 2.5a2.121 2.121 0 1 1 3 3L12 15l-4 1 1-4z"></path>
                </svg>
            </div>
            <h1 id="headerTitle">MegaStreamer Link Transfer</h1>
            <p id="descText" class="subtitle">Links kopieren & an Kodi senden</p>
        </header>
        
        <div class="textarea-container">
            <textarea id="linksInput" placeholder="Fuege deine MEGA- oder GoFile-Links hier ein... (einer pro Zeile)"></textarea>
        </div>
        
        <div class="file-upload-wrapper">
            <label class="file-upload-btn">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path>
                </svg>
                <span id="fileBtnText">TXT- / Links-Datei auswaehlen</span>
                <input type="file" id="fileInput" accept=".txt,.links">
            </label>
        </div>
        
        <button id="sendBtn" class="btn-send">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                <line x1="22" y1="2" x2="11" y2="13"></line>
                <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
            </svg>
            <span>An Kodi senden</span>
        </button>
    </div>

    <div id="toast" class="toast">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="20 6 9 17 4 12"></polyline>
        </svg>
        <span>Erfolgreich uebertragen!</span>
    </div>

    <script>
        const linksInput = document.getElementById('linksInput');
        const fileInput = document.getElementById('fileInput');
        const sendBtn = document.getElementById('sendBtn');
        const toast = document.getElementById('toast');

        // Dynamic Language translation based on user's browser language
        const userLang = navigator.language || navigator.userLanguage;
        const isDe = userLang.startsWith('de');
        
        const translations = {
            de: {
                title: 'MegaStreamer - Link Transfer',
                header: 'MegaStreamer Link Transfer',
                desc: 'Links kopieren & an Kodi senden',
                placeholder: 'Füge deine MEGA- oder GoFile-Links hier ein... (einer pro Zeile)',
                fileBtn: 'TXT- / Links-Datei auswählen',
                sendBtn: 'An Kodi senden',
                sending: 'Wird gesendet...',
                toast: 'Erfolgreich übertragen!',
                errSend: 'Fehler beim Senden der Links an Kodi.',
                errNet: 'Netzwerkfehler beim Senden an Kodi.'
            },
            en: {
                title: 'MegaStreamer - Link Transfer',
                header: 'MegaStreamer Link Transfer',
                desc: 'Copy links & send them to Kodi',
                placeholder: 'Paste your MEGA or GoFile links here... (one per line)',
                fileBtn: 'Select TXT / Links file',
                sendBtn: 'Send to Kodi',
                sending: 'Sending...',
                toast: 'Successfully transferred!',
                errSend: 'Error sending links to Kodi.',
                errNet: 'Network error while sending to Kodi.'
            }
        };

        const t = isDe ? translations.de : translations.en;

        // Apply translations
        document.title = t.title;
        document.getElementById('headerTitle').innerText = t.header;
        document.getElementById('descText').innerText = t.desc;
        linksInput.placeholder = t.placeholder;
        document.getElementById('fileBtnText').innerText = t.fileBtn;
        sendBtn.querySelector('span').innerText = t.sendBtn;
        toast.querySelector('span').innerText = t.toast;

        // Fetch initial shared text from Kodi on load
        async function fetchInitialText() {
            try {
                const response = await fetch('/transfer/get');
                if (response.ok) {
                    const data = await response.json();
                    if (data.text) {
                        linksInput.value = data.text;
                    }
                }
            } catch (err) {
                console.error("Fehler beim Abrufen der bestehenden Links / Error fetching existing links:", err);
            }
        }
        fetchInitialText();

        // Handle File upload
        fileInput.addEventListener('change', (e) => {
            const file = e.target.files[0];
            if (!file) return;

            const reader = new FileReader();
            reader.onload = (event) => {
                const content = event.target.result;
                if (linksInput.value.trim()) {
                    linksInput.value = linksInput.value.trim() + '\\n' + content;
                } else {
                    linksInput.value = content;
                }
            };
            reader.readAsText(file);
        });

        // Handle Send button click
        sendBtn.addEventListener('click', async () => {
            const text = linksInput.value;
            sendBtn.disabled = true;
            sendBtn.style.opacity = '0.7';
            sendBtn.querySelector('span').innerText = t.sending;

            try {
                const response = await fetch('/transfer/post', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ text: text })
                });

                if (response.ok) {
                    showToast();
                } else {
                    alert(t.errSend);
                }
            } catch (err) {
                console.error(err);
                alert(t.errNet);
            } finally {
                sendBtn.disabled = false;
                sendBtn.style.opacity = '1';
                sendBtn.querySelector('span').innerText = t.sendBtn;
            }
        });

        function showToast() {
            toast.classList.add('show');
            setTimeout(() => {
                toast.classList.remove('show');
            }, 3000);
        }
    </script>
</body>
</html>
"""

class LinkTransferHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        if parsed_path.path == '/':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode('utf-8'))
        elif parsed_path.path == '/transfer/get':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            import xbmcgui
            shared_text = xbmcgui.Window(10000).getProperty("megastreamer.shared_text")
            response = json.dumps({"text": shared_text})
            self.wfile.write(response.encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed_path = urllib.parse.urlparse(self.path)
        if parsed_path.path == '/transfer/post':
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            try:
                data = json.loads(post_data.decode('utf-8'))
                text = data.get('text', '')
                import xbmcgui
                xbmcgui.Window(10000).setProperty("megastreamer.shared_text", text)
                
                import xbmc
                xbmc.executebuiltin('Notification("MegaStreamer", "Neue Links vom Handy empfangen!", 3000)')
                
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"success": True}).encode('utf-8'))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip

def make_1x1_bmp(bgr_bytes):
    header = bytearray([
        0x42, 0x4D,             # Signature: 'BM'
        0x3A, 0x00, 0x00, 0x00, # File size: 58 bytes
        0x00, 0x00, 0x00, 0x00, # Reserved
        0x36, 0x00, 0x00, 0x00, # Data offset: 54 bytes
        0x28, 0x00, 0x00, 0x00, # DIB header size: 40 bytes
        0x01, 0x00, 0x00, 0x00, # Width: 1 pixel
        0x01, 0x00, 0x00, 0x00, # Height: 1 pixel
        0x01, 0x00,             # Planes: 1
        0x18, 0x00,             # Bits per pixel: 24 (RGB)
        0x00, 0x00, 0x00, 0x00, # Compression: none
        0x04, 0x00, 0x00, 0x00, # Image size: 4 bytes (padded)
        0x13, 0x0B, 0x00, 0x00, # X pixels per meter (2835)
        0x13, 0x0B, 0x00, 0x00, # Y pixels per meter (2835)
        0x00, 0x00, 0x00, 0x00, # Colors in color table
        0x00, 0x00, 0x00, 0x00  # Important colors
    ])
    return bytes(header + bgr_bytes + b'\x00')

def process_shared_text(addon, text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    mega_links_to_import = []
    gofile_folders_to_import = []
    
    for line in lines:
        url = line.strip('"').strip("'").strip()
        link_type, handle, key = parse_mega_url(url)
        if link_type:
            mega_links_to_import.append((url, link_type, handle, key))
            continue
            
        if "gofile.io/" in url:
            folder_id = url.split("gofile.io/")[-1].strip("/")
            if folder_id.startswith("d/"):
                folder_id = folder_id[2:]
            gofile_folders_to_import.append(folder_id)
        elif len(url) == 6 or (url.startswith("d/") and len(url) == 8):
            folder_id = url
            if folder_id.startswith("d/"):
                folder_id = folder_id[2:]
            if re.match(r"^[A-Za-z0-9_-]+$", folder_id):
                gofile_folders_to_import.append(folder_id)
                
    mega_imported_count = 0
    if mega_links_to_import:
        slot = addon.getSetting("streaming_account") or "1"
        try:
            client = get_mega_client_for_slot(addon, slot)
            sid = client.sid
        except Exception:
            sid = None
            
        links = load_imported_links(addon)
        for url, link_type, handle, key in mega_links_to_import:
            if any(l.get("handle") == handle for l in links):
                continue
                
            name = f"Importiert ({handle})"
            try:
                if link_type == "file":
                    info = get_file_info(url, {"User-Agent": "Mozilla/5.0"}, sid=sid)
                    name = info["data"]["at"]["n"]
                elif link_type == "folder":
                    if sid:
                        files = client.get_public_folder_files(handle, key)
                        root_node = None
                        for node in files.values():
                            if node.get('p') not in files:
                                root_node = node
                                break
                        if root_node and root_node.get('a'):
                            name = root_node['a']['n']
            except Exception:
                pass
                
            links.append({
                "url": url,
                "type": link_type,
                "handle": handle,
                "key": key,
                "name": name,
                "hash": hashlib.md5(url.encode('utf-8')).hexdigest()
            })
            mega_imported_count += 1
        save_imported_links(addon, links)
        
    gofile_imported_count = 0
    if gofile_folders_to_import:
        folders = load_gofile_folders(addon)
        from megastreamer.gofile import GofileClient
        gofile_client = GofileClient(addon)
        
        for folder_id in gofile_folders_to_import:
            if any(f['id'] == folder_id for f in folders):
                continue
                
            folder_name = f"GoFile Ordner {folder_id}"
            try:
                data = gofile_client.get_folder_contents(folder_id)
                folder_name = urllib.parse.unquote(data.get("name") or folder_name)
            except Exception:
                pass
                
            folders.append({"id": folder_id, "name": folder_name})
            gofile_imported_count += 1
        save_gofile_folders(addon, folders)
        
    return mega_imported_count, gofile_imported_count

class LinkTransferWindow(xbmcgui.WindowDialog):
    def __init__(self, ip, port, qr_path, white_bmp):
        import xbmcaddon
        addon = xbmcaddon.Addon(id="plugin.video.megastreamer")
        self.ip = ip
        self.port = port
        self.qr_path = qr_path
        self.white_bmp = white_bmp
        self.should_close = False
        self.imported = False
        
        # Build UI
        bg = xbmcgui.ControlImage(0, 0, 1280, 720, self.white_bmp)
        self.addControl(bg)
        bg.setColorDiffuse('0xDD070B19') # 85% opacity dark premium indigo
        
        card_border = xbmcgui.ControlImage(138, 78, 1004, 564, self.white_bmp)
        self.addControl(card_border)
        card_border.setColorDiffuse('0x22FFFFFF') # subtle border
        
        card_bg = xbmcgui.ControlImage(140, 80, 1000, 560, self.white_bmp)
        self.addControl(card_bg)
        card_bg.setColorDiffuse('0xFF111827') # solid slate grey
        
        header = xbmcgui.ControlLabel(180, 100, 920, 40, addon.getLocalizedString(30200) or "MegaStreamer Link-Transfer", font='font14', textColor='0xFFFFFFFF')
        self.addControl(header)
        
        qr_card = xbmcgui.ControlImage(180, 160, 320, 420, self.white_bmp)
        self.addControl(qr_card)
        qr_card.setColorDiffuse('0xFF1F2937')
        
        self.qr_image = xbmcgui.ControlImage(215, 190, 250, 250, self.qr_path)
        self.addControl(self.qr_image)
        
        instr1 = xbmcgui.ControlLabel(195, 460, 290, 30, addon.getLocalizedString(30201) or "Scan QR code with your mobile", font='font12', textColor='0xFF9CA3AF', alignment=2)
        self.addControl(instr1)
        
        instr2 = xbmcgui.ControlLabel(195, 490, 290, 30, addon.getLocalizedString(30202) or "or open in browser:", font='font11', textColor='0xFF6B7280', alignment=2)
        self.addControl(instr2)
        
        url_str = f"http://{self.ip}:{self.port}/"
        url_label = xbmcgui.ControlLabel(195, 520, 290, 30, url_str, font='font12', textColor='0xFF3B82F6', alignment=2)
        self.addControl(url_label)
        
        text_header = xbmcgui.ControlLabel(540, 160, 560, 30, addon.getLocalizedString(30203) or "Preview of received links / text:", font='font13', textColor='0xFF10B981')
        self.addControl(text_header)
        
        text_card = xbmcgui.ControlImage(540, 200, 560, 260, self.white_bmp)
        self.addControl(text_card)
        text_card.setColorDiffuse('0xFF0F172A')
        
        self.textbox = xbmcgui.ControlTextBox(555, 215, 530, 230, font='font12', textColor='0xFFE5E7EB')
        self.addControl(self.textbox)
        self.textbox.setText(addon.getLocalizedString(30204) or "Waiting for connection and text input on mobile...")
        
        info_border = xbmcgui.ControlImage(538, 483, 564, 104, self.white_bmp)
        self.addControl(info_border)
        info_border.setColorDiffuse('0xFF10B981') # solid emerald border
        
        info_bg = xbmcgui.ControlImage(540, 485, 560, 100, self.white_bmp)
        self.addControl(info_bg)
        info_bg.setColorDiffuse('0x2210B981') # beautiful transparent emerald background
        
        info_label = xbmcgui.ControlLabel(
            555, 495, 530, 80,
            addon.getLocalizedString(30205) or "1. Scan the QR code or open the link on your mobile.\n2. Enter links & tap Send.\n3. Kodi will process the links automatically!",
            font='font12',
            textColor='0xFF10B981'
        )
        self.addControl(info_label)
        
        close_label = xbmcgui.ControlLabel(
            540, 600, 560, 30,
            addon.getLocalizedString(30206) or "Press [ Back ] or [ Escape ] to cancel",
            font='font12',
            textColor='0xFF9CA3AF',
            alignment=2
        )
        self.addControl(close_label)

    def onAction(self, action):
        if action.getId() in [9, 10, 13, 92]:
            self.should_close = True
            self.close()

class UIUpdaterThread(threading.Thread):
    def __init__(self, dialog):
        super(UIUpdaterThread, self).__init__()
        self.dialog = dialog
        self.running = True

    def run(self):
        import xbmcaddon
        addon = xbmcaddon.Addon(id="plugin.video.megastreamer")
        last_text = None
        while self.running and not self.dialog.should_close:
            try:
                import xbmcgui
                shared_text = xbmcgui.Window(10000).getProperty("megastreamer.shared_text")
                if shared_text != last_text:
                    last_text = shared_text
                    if shared_text.strip():
                        self.dialog.textbox.setText(addon.getLocalizedString(30207) or "Links received! Importing automatically in 2 seconds...")
                        time.sleep(2.0)
                        self.dialog.imported = True
                        self.dialog.should_close = True
                        self.dialog.close()
                        break
                    else:
                        self.dialog.textbox.setText(addon.getLocalizedString(30204) or "Waiting for connection and text input on mobile...")
            except Exception:
                pass
            time.sleep(0.5)

class OAuthRedirectListener(threading.Thread):
    def __init__(self, port=53682):
        super(OAuthRedirectListener, self).__init__()
        self.port = port
        self.code = None
        self.running = True
        self.sock = None

    def run(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind(('127.0.0.1', self.port))
            self.sock.listen(1)
            self.sock.settimeout(2.0)
            
            while self.running:
                try:
                    conn, addr = self.sock.accept()
                    request_data = conn.recv(2048).decode('utf-8', errors='ignore')
                    
                    lines = request_data.split('\n')
                    if len(lines) > 0:
                        parts = lines[0].split(' ')
                        if len(parts) > 1:
                            path = parts[1]
                            parsed = urllib.parse.urlparse(path)
                            params = urllib.parse.parse_qs(parsed.query)
                            self.code = params.get('code', [None])[0]
                    
                    response_body = """
                    <html>
                    <head>
                        <title>MegaStreamer Autorisierung</title>
                        <meta charset="utf-8">
                    </body style="font-family: Arial, sans-serif; text-align: center; padding-top: 50px; background-color: #121212; color: #ffffff;">
                        <h2 style="color: #4CAF50;">✔ Erfolgreich autorisiert!</h2>
                        <p>MegaStreamer hat die Anmeldedaten empfangen.</p>
                        <p>Sie koennen dieses Browserfenster jetzt schliessen und zu Kodi zurückkehren.</p>
                    </body>
                    </html>
                    """
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n" + response_body.encode('utf-8'))
                    conn.close()
                    self.running = False
                except socket.timeout:
                    continue
                except Exception:
                    break
        except Exception:
            pass
        finally:
            try:
                self.sock.close()
            except Exception:
                pass

    def stop(self):
        self.running = False


def run_oauth_flow(client, addon):
    listener = OAuthRedirectListener()
    listener.daemon = True
    listener.start()

    auth_url = client.get_auth_url()
    
    try:
        import webbrowser
        webbrowser.open(auth_url)
    except Exception:
        pass

    dialog = xbmcgui.DialogProgress()
    dialog.create(
        "Google Drive Verbindung",
        "Ein Browserfenster wurde geoeffnet (falls unterstuetzt).\n"
        "Falls nicht, rufen Sie bitte folgende URL im Browser auf:\n"
        f"[COLOR yellow]{auth_url}[/COLOR]\n\n"
        "Warte auf Freigabe..."
    )

    start_time = time.time()
    expires_in = 300
    success = False
    code = None

    try:
        import time as pytime
        while pytime.time() - start_time < expires_in:
            if dialog.iscanceled():
                break

            if listener.code:
                code = listener.code
                success = True
                break

            elapsed = pytime.time() - start_time
            pct = int((elapsed / expires_in) * 100)
            dialog.update(
                pct,
                "Ein Browserfenster wurde geoeffnet (falls unterstuetzt).\n"
                "Falls nicht, rufen Sie bitte folgende URL im Browser auf:\n"
                f"[COLOR yellow]{auth_url}[/COLOR]\n\n"
                f"Warte auf Freigabe... ({int(expires_in - elapsed)}s verbleibend)"
            )
            pytime.sleep(1)
    finally:
        dialog.close()
        listener.stop()

    if not success:
        manual_code = xbmcgui.Dialog().input(
            "Google Drive Autorisierung",
            "Geben Sie den 'code' aus der Adresszeile ein (oder leer zum Abbrechen):",
            type=xbmcgui.INPUT_ALPHANUM
        )
        if manual_code:
            code = manual_code.strip()
            success = True

    if success and code:
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            client.exchange_code(code)
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            addon.setSetting("gdrive_enabled", "true")
            xbmcgui.Dialog().ok("Erfolgreich", addon.getLocalizedString(30066) or "Google Drive erfolgreich verbunden.")
            return True
        except Exception as ex:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Verbindungsfehler", str(ex))
            return False
            
    xbmcgui.Dialog().notification("Google Drive", "Verbindung abgebrochen.")
    return False


def show_error(title, message):
    xbmcgui.Dialog().ok(title, message)


def get_session_file_path(addon, email):
    email_hash = hashlib.sha256(email.lower().encode('utf-8')).hexdigest()[:12]
    profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile_path):
        xbmcvfs.mkdir(profile_path)
    return os.path.join(profile_path, f'session_{email_hash}.json')


def load_cached_session(addon, email):
    session_file = get_session_file_path(addon, email)
    if os.path.exists(session_file):
        try:
            with open(session_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if data.get("email") == email.lower() and data.get("sid") and data.get("master_key"):
                return data
        except Exception as e:
            xbmc.log(f"[megastreamer] Error loading session cache for {email}: {e}", xbmc.LOGERROR)
    return None


def save_cached_session(addon, email, client):
    session_file = get_session_file_path(addon, email)
    try:
        session_data = client.dump_session()
        session_data["email"] = email.lower()
        with open(session_file, 'w', encoding='utf-8') as f:
            json.dump(session_data, f)
    except Exception as e:
        xbmc.log(f"[megastreamer] Error saving session cache for {email}: {e}", xbmc.LOGERROR)


def clear_cached_session(addon, email):
    session_file = get_session_file_path(addon, email)
    if os.path.exists(session_file):
        try:
            os.remove(session_file)
        except Exception as e:
            xbmc.log(f"[megastreamer] Error clearing session cache: {e}", xbmc.LOGERROR)


def get_account_credentials(addon, slot):
    slot_str = "" if slot == "1" else f"_{slot}"
    email = addon.getSetting(f"megaemail{slot_str}")
    password_raw = addon.getSetting(f"megapassword{slot_str}")
    
    if not email or not password_raw:
        return None, None
        
    if password_raw.startswith("enc_"):
        password = decrypt_password(password_raw[4:])
    else:
        password = password_raw
        addon.setSetting(f"megapassword{slot_str}", "enc_" + encrypt_password(password))
        
    return email, password


def get_gdrive_credentials(addon):
    client_id = addon.getSetting("gdrive_client_id").strip()
    secret_raw = addon.getSetting("gdrive_client_secret").strip()
    
    if not client_id or not secret_raw:
        raise ValueError(
            "Google Drive Client-ID und Client-Secret sind zwingend erforderlich!\n"
            "Bitte erstellen Sie eine Desktop-Anwendung in der Google Cloud Console und tragen Sie beide Werte in den Addon-Einstellungen ein."
        )
        
    if secret_raw.startswith("enc_"):
        client_secret = decrypt_password(secret_raw[4:])
    else:
        client_secret = secret_raw
        addon.setSetting("gdrive_client_secret", "enc_" + encrypt_password(client_secret))
        
    return client_id, client_secret


def get_mega_client_for_slot(addon, slot):
    email, password = get_account_credentials(addon, slot)
    if not email or not password:
        raise ValueError(f"Keine Zugangsdaten für Slot {slot} hinterlegt. Bitte in den Einstellungen eintragen.")
        
    client = MegaClient(email, password)
    cached = load_cached_session(addon, email)
    if cached:
        xbmc.log(f"[megastreamer] Using cached session ID for Slot {slot}.", xbmc.LOGINFO)
        client.load_session(cached["sid"], cached["master_key"], cached.get("root_id"))
    else:
        xbmc.log(f"[megastreamer] No cached session for Slot {slot}, performing fresh login.", xbmc.LOGINFO)
        if not client.login():
            raise ValueError(f"Login für Slot {slot} fehlgeschlagen. Bitte prüfe E-Mail und Passwort.")
        save_cached_session(addon, email, client)
    return client


def parse_mega_url(url):
    # Public file
    m = re.match(r"^https?://mega(?:\.co)?\.nz/file/([A-Za-z0-9_-]+)#([A-Za-z0-9_-]+)$", url)
    if m:
        return "file", m.group(1), m.group(2)
    m = re.match(r"^https?://mega(?:\.co)?\.nz/#!([A-Za-z0-9_-]+)!([A-Za-z0-9_-]+)$", url)
    if m:
        return "file", m.group(1), m.group(2)

    # Public folder
    m = re.match(r"^https?://mega(?:\.co)?\.nz/folder/([A-Za-z0-9_-]+)#([A-Za-z0-9_-]+)$", url)
    if m:
        return "folder", m.group(1), m.group(2)
    m = re.match(r"^https?://mega(?:\.co)?\.nz/#F!([A-Za-z0-9_-]+)!([A-Za-z0-9_-]+)$", url)
    if m:
        return "folder", m.group(1), m.group(2)

    return None, None, None


def get_imported_file_path(addon):
    profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile_path):
        xbmcvfs.mkdir(profile_path)
    return os.path.join(profile_path, 'imported.json')


def load_imported_links(addon):
    path = get_imported_file_path(addon)
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return []


def save_imported_links(addon, links):
    path = get_imported_file_path(addon)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(links, f, indent=4, ensure_ascii=False)
    except Exception as e:
        xbmc.log(f"[megastreamer] Error saving imported links: {e}", xbmc.LOGERROR)
def handle_resume_prompt(addon, name):
    # Check if bookmarks are enabled
    enabled = True
    try:
        enabled = addon.getSettingBool("bookmarks")
    except Exception:
        try:
            enabled = addon.getSetting("bookmarks").lower() == "true"
        except Exception:
            pass
            
    if not enabled:
        return 0

    profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
    from megastreamer.player import Bookmarks
    bookmarks = Bookmarks(profile_path)
    bookmark = bookmarks.get_bookmark(name)
    
    if bookmark:
        time_seconds, total_time = bookmark
        # Format time for display
        minutes = int(time_seconds // 60)
        seconds = int(time_seconds % 60)
        time_str = f"{minutes:02d}:{seconds:02d}"
        
        # Check auto-resume
        auto_resume = False
        try:
            auto_resume = addon.getSettingBool("bookmarks_auto")
        except Exception:
            try:
                auto_resume = addon.getSetting("bookmarks_auto").lower() == "true"
            except Exception:
                pass
                
        if auto_resume:
            return time_seconds
            
        dialog = xbmcgui.Dialog()
        title = addon.getLocalizedString(30103) or "Resume playback"
        msg = (addon.getLocalizedString(30104) or "Resume playback from %s?") % time_str
        btn_resume = addon.getLocalizedString(30103) or "Resume"
        btn_start = addon.getLocalizedString(30105) or "Start from beginning"
        btn_cancel = addon.getLocalizedString(30025) or "Cancel"
        
        choice = dialog.select(
            f"{title} — {msg}",
            [btn_resume, btn_start, btn_cancel],
            preselect=0
        )
        if choice == 0:
            return time_seconds
        elif choice == 1:
            bookmarks.delete_bookmark(name)
            return 0
        else:
            return -1
    return 0
def get_gofile_folders_path(addon):
    profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile_path):
        xbmcvfs.mkdir(profile_path)
    return os.path.join(profile_path, 'gofile_folders.json')


def load_gofile_folders(addon):
    path = get_gofile_folders_path(addon)
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return []


def save_gofile_folders(addon, folders):
    path = get_gofile_folders_path(addon)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(folders, f, indent=4, ensure_ascii=False)
    except Exception as e:
        xbmc.log(f"[megastreamer] Error saving GoFile folders: {e}", xbmc.LOGERROR)


if __name__ == "__main__":
    addon = xbmcaddon.Addon(id="plugin.video.megastreamer")
    
    # Auto-encrypt passwords across all 5 slots upon any addon interaction
    for slot in ["1", "2", "3", "4", "5"]:
        try:
            get_account_credentials(addon, slot)
        except Exception:
            pass
    try:
        get_gdrive_credentials(addon)
    except Exception:
        pass

    plugin_url = sys.argv[0] if len(sys.argv) > 0 else ""
    
    plugin_handle = -1
    if len(sys.argv) > 1 and sys.argv[1]:
        try:
            plugin_handle = int(sys.argv[1])
        except ValueError:
            pass
            
    params = {}
    if len(sys.argv) > 2 and sys.argv[2]:
        params = dict(parse_qsl(sys.argv[2].replace("?", "")))
        
    action = params.get("action")

    if action == "play":
        # Stream a single public direct link
        xbmc.executebuiltin("Dialog.Close(busydialog)")
        mega_url = params.get("url")
        user_agent = params.get("user_agent", "Mozilla/5.0")
        proxy = params.get("proxy")
        
        # Use Primary Streaming Account session ID if available to route quota
        sid = None
        try:
            slot = addon.getSetting("streaming_account")
            email, _ = get_account_credentials(addon, slot)
            if email:
                cached = load_cached_session(addon, email)
                if cached:
                    sid = cached.get("sid")
        except Exception:
            pass

        info = get_file_info(mega_url, {"User-Agent": user_agent}, sid=sid, proxy=proxy)
        filename = info["data"]["at"]["n"]
        offset = handle_resume_prompt(addon, filename)
        if offset < 0:
            xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
            sys.exit(0)
        if offset > 0:
            window = xbmcgui.Window(10000)
            window.setProperty("megastreamer.resume_name", filename)
            window.setProperty("megastreamer.resume_offset", str(offset))

        listitem = xbmcgui.ListItem(filename)
        init_and_play(mega_url, user_agent, listitem=listitem, plugin_handle=plugin_handle, sid=sid, proxy=proxy)

    elif action == "play_private":
        # Play private file using slot session
        file_id = params.get("file_id")
        slot = params.get("slot") or addon.getSetting("streaming_account") or "1"
        email, password = get_account_credentials(addon, slot)

        if not email or not password:
            show_error("megastreamer", addon.getLocalizedString(30171) or "Bitte trage die MEGA-Zugangsdaten in den Addon-Einstellungen ein.")
            addon.openSettings()
            sys.exit(0)

        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            try:
                client = get_mega_client_for_slot(addon, slot)
                files = client.get_files()
                if file_id not in files:
                    raise ValueError("Datei nicht gefunden.")
                file_node = files[file_id]
                direct_link_data = client.get_download_link(file_id)
            except MegaSessionExpiredException:
                clear_cached_session(addon, email)
                client = get_mega_client_for_slot(addon, slot)
                files = client.get_files()
                if file_id not in files:
                    raise ValueError("Datei nicht gefunden.")
                file_node = files[file_id]
                direct_link_data = client.get_download_link(file_id)

            key_hex = struct.pack('!4I', *file_node['k']).hex()
            iv_hex = struct.pack('!4I', *file_node['iv']).hex()

            xbmc.executebuiltin("Dialog.Close(busydialog)")
            filename = file_node['a']['n']
            offset = handle_resume_prompt(addon, filename)
            if offset < 0:
                xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                sys.exit(0)
            if offset > 0:
                window = xbmcgui.Window(10000)
                window.setProperty("megastreamer.resume_name", filename)
                window.setProperty("megastreamer.resume_offset", str(offset))

            listitem = xbmcgui.ListItem(filename)
            subtitles = get_private_subtitle_streams(client, files, file_id)
            init_and_play_private(
                direct_url=direct_link_data['g'],
                key_hex=key_hex,
                iv_hex=iv_hex,
                size=direct_link_data['s'],
                name=filename,
                listitem=listitem,
                plugin_handle=plugin_handle,
                subtitles=subtitles
            )
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("megastreamer Error", str(e))

    elif action == "list_private":
        # Private cloud browsing
        slot = params.get("slot") or addon.getSetting("streaming_account") or "1"
        email, password = get_account_credentials(addon, slot)

        if not email or not password:
            show_error("megastreamer", "Bitte trage die MEGA-Zugangsdaten in den Addon-Einstellungen ein.")
            addon.openSettings()
            xbmcplugin.endOfDirectory(plugin_handle, False)
        else:
            xbmc.executebuiltin("ActivateWindow(busydialog)")
            try:
                try:
                    client = get_mega_client_for_slot(addon, slot)
                    files = client.get_files()
                except MegaSessionExpiredException:
                    clear_cached_session(addon, email)
                    client = get_mega_client_for_slot(addon, slot)
                    files = client.get_files()

                xbmc.executebuiltin("Dialog.Close(busydialog)")
                folder_id = params.get("folder_id")
                if not folder_id:
                    folder_id = client.root_id

                # Categorize and sort folders and files ascending
                subfolders = []
                playable_files = []
                for handle, node in files.items():
                    if node.get('p') == folder_id:
                        if node['t'] == 1:
                            subfolders.append(node)
                        elif node['t'] == 0:
                            name_lower = node['a']['n'].lower()
                            extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                                          '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
                            if any(name_lower.endswith(ext) for ext in extensions):
                                playable_files.append(node)

                # Sort alphabetically ascending
                subfolders.sort(key=lambda x: x['a']['n'].lower())
                playable_files.sort(key=lambda x: x['a']['n'].lower())

                # Add folders first
                for node in subfolders:
                    handle = node['h']
                    url = f"{plugin_url}?action=list_private&folder_id={handle}&slot={slot}"
                    listitem = xbmcgui.ListItem(label=node['a']['n'])
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)

                # Add playable files
                for node in playable_files:
                    handle = node['h']
                    url = f"{plugin_url}?action=play_private&file_id={handle}&slot={slot}"
                    listitem = xbmcgui.ListItem(label=node['a']['n'])
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)

                xbmcplugin.setContent(plugin_handle, 'videos')
                xbmcplugin.addSortMethod(plugin_handle, xbmcplugin.SORT_METHOD_LABEL)
                xbmcplugin.endOfDirectory(plugin_handle, True)
            except Exception as e:
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                show_error("megastreamer Error", str(e))
                xbmcplugin.endOfDirectory(plugin_handle, False)

    elif action == "import_file":
        # Import MEGA Links from a text file (.txt or .links)
        file_path = xbmcgui.Dialog().browse(1, addon.getLocalizedString(30043) or "Links-Datei auswählen", "files", ".txt|.links")
        if file_path:
            xbmc.executebuiltin("ActivateWindow(busydialog)")
            try:
                f = xbmcvfs.File(file_path, 'r')
                content = f.read()
                f.close()
                
                if isinstance(content, bytes):
                    content = content.decode('utf-8', errors='ignore')
                    
                lines = [line.strip() for line in content.splitlines() if line.strip()]
                valid_urls = []
                for line in lines:
                    parts = [p.strip().strip('"').strip("'") for p in line.split(';')]
                    if not parts or not parts[0]:
                        continue
                    url = parts[0]
                    link_type, handle, key = parse_mega_url(url)
                    if link_type:
                        custom_name = parts[1] if len(parts) > 1 and parts[1] else None
                        category = parts[2] if len(parts) > 2 and parts[2] else None
                        year = parts[3] if len(parts) > 3 and parts[3] else None
                        valid_urls.append((url, link_type, handle, key, custom_name, category, year))
                        
                if not valid_urls:
                    xbmc.executebuiltin("Dialog.Close(busydialog)")
                    show_error("megastreamer", "Keine gültigen MEGA-Links in der Datei gefunden.")
                else:
                    slot = addon.getSetting("streaming_account")
                    client = get_mega_client_for_slot(addon, slot)
                    links = load_imported_links(addon)
                    imported_count = 0
                    
                    for url, link_type, handle, key, custom_name, category, year in valid_urls:
                        exists = False
                        for link in links:
                            if link.get("handle") == handle:
                                exists = True
                                break
                        if exists:
                            continue
                            
                        name = custom_name if custom_name else f"Importiert ({handle})"
                        if not custom_name:
                            try:
                                if link_type == "file":
                                    info = get_file_info(url, {"User-Agent": "Mozilla/5.0"}, sid=client.sid)
                                    name = info["data"]["at"]["n"]
                                elif link_type == "folder":
                                    files = client.get_public_folder_files(handle, key)
                                    root_node = None
                                    for node in files.values():
                                        if node.get('p') not in files:
                                            root_node = node
                                            break
                                    if root_node and root_node.get('a'):
                                        name = root_node['a']['n']
                            except Exception:
                                pass
                                
                        links.append({
                            "url": url,
                            "type": link_type,
                            "handle": handle,
                            "key": key,
                            "name": name,
                            "category": category,
                            "year": year,
                            "hash": hashlib.md5(url.encode('utf-8')).hexdigest()
                        })
                        imported_count += 1
                        
                    save_imported_links(addon, links)
                    xbmc.executebuiltin("Dialog.Close(busydialog)")
                    
                    msg = addon.getLocalizedString(30045) or "{0} Links erfolgreich importiert."
                    xbmcgui.Dialog().notification("megastreamer", msg.format(imported_count))
                    xbmc.executebuiltin("Container.Refresh")
            except Exception as e:
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                show_error("megastreamer Error", str(e))

    elif action == "list_imported":
        # List all permanently imported MEGA files and folders
        links = load_imported_links(addon)
        links.sort(key=lambda x: x.get("name", "").lower())
        for link in links:
            name = link["name"]
            handle = link["handle"]
            key = link["key"]
            l_hash = link["hash"]
            
            if link["type"] == "folder":
                url = f"{plugin_url}?action=browse_public_folder&folder_id={handle}&folder_key={key}"
                listitem = xbmcgui.ListItem(label=name)
                listitem.setArt({'icon': 'DefaultFolder.png'})
                is_folder = True
            else:
                url = f"{plugin_url}?action=play_public_file&file_id={handle}&folder_key={key}"
                listitem = xbmcgui.ListItem(label=name)
                listitem.setProperty("IsPlayable", "true")
                listitem.setArt({'icon': 'DefaultVideo.png'})
                is_folder = False
                
            # Set metadata labels if present
            info_labels = {}
            if link.get("category"):
                info_labels["genre"] = link["category"]
            if link.get("year"):
                try:
                    info_labels["year"] = int(link["year"])
                except ValueError:
                    pass
            if info_labels:
                listitem.setInfo('video', info_labels)
                
            # Context menu to remove or rename import
            rem_label = addon.getLocalizedString(30025) or "Import entfernen"
            ren_label = addon.getLocalizedString(30046) or "Import umbenennen"
            listitem.addContextMenuItems([
                (rem_label, f"RunPlugin({plugin_url}?action=delete_import&hash={l_hash})"),
                (ren_label, f"RunPlugin({plugin_url}?action=rename_import&hash={l_hash})")
            ])
            xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, is_folder)
            
        xbmcplugin.endOfDirectory(plugin_handle, True)

    elif action == "delete_import":
        # Delete an imported link from persistent imported.json
        l_hash = params.get("hash")
        links = load_imported_links(addon)
        links = [l for l in links if l.get("hash") != l_hash]
        save_imported_links(addon, links)
        xbmc.executebuiltin("Container.Refresh")

    elif action == "rename_import":
        # Rename an imported link in persistent imported.json
        l_hash = params.get("hash")
        links = load_imported_links(addon)
        target_link = next((l for l in links if l.get("hash") == l_hash), None)
        if target_link:
            current_name = target_link.get("name", "")
            title = addon.getLocalizedString(30047) or "Neuen Namen eingeben:"
            new_name = xbmcgui.Dialog().input(title, defaultt=current_name)
            if new_name and new_name != current_name:
                target_link["name"] = new_name
                save_imported_links(addon, links)
                xbmc.executebuiltin("Container.Refresh")

    elif action == "browse_public_folder":
        # Browse public shared folder
        folder_id = params.get("folder_id")
        folder_key = params.get("folder_key")
        subfolder_id = params.get("subfolder_id")
        
        slot = addon.getSetting("streaming_account")
        
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            client = get_mega_client_for_slot(addon, slot)
            files = client.get_public_folder_files(folder_id, folder_key)
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            
            # Find the root node of this share (whose parent is not in files)
            root_node = None
            for node in files.values():
                if node.get('p') not in files:
                    root_node = node
                    break
            current_parent = subfolder_id if subfolder_id else (root_node['h'] if root_node else folder_id)
            folder_name = root_node['a']['n'] if root_node else "Shared Folder"
            
            # Special command: Play all as playlist
            play_all_label = f"[ {addon.getLocalizedString(30024) or 'Alle abspielen (Playlist)'} ]"
            sub_param = f"&subfolder_id={subfolder_id}" if subfolder_id else ""
            url_play_all = f"{plugin_url}?action=play_all_public_folder&folder_id={folder_id}&folder_key={folder_key}{sub_param}"
            listitem = xbmcgui.ListItem(label=play_all_label)
            listitem.setArt({'icon': 'DefaultMusicPlaylists.png'})
            xbmcplugin.addDirectoryItem(plugin_handle, url_play_all, listitem, False)

            # Categorize and sort folders and files ascending
            subfolders = []
            playable_files = []
            for handle, node in files.items():
                if node.get('p') == current_parent:
                    if node['t'] == 1:
                        subfolders.append(node)
                    elif node['t'] == 0:
                        name_lower = node['a']['n'].lower()
                        extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                                      '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
                        if any(name_lower.endswith(ext) for ext in extensions):
                            playable_files.append(node)

            # Sort alphabetically ascending
            subfolders.sort(key=lambda x: x['a']['n'].lower())
            playable_files.sort(key=lambda x: x['a']['n'].lower())

            # Add folders first
            for node in subfolders:
                handle = node['h']
                url = f"{plugin_url}?action=browse_public_folder&folder_id={folder_id}&folder_key={folder_key}&subfolder_id={handle}"
                listitem = xbmcgui.ListItem(label=node['a']['n'])
                listitem.setArt({'icon': 'DefaultFolder.png'})
                xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)

            # Add playable files
            for node in playable_files:
                handle = node['h']
                url = f"{plugin_url}?action=play_public_file&folder_id={folder_id}&file_id={handle}&folder_key={folder_key}"
                listitem = xbmcgui.ListItem(label=node['a']['n'])
                listitem.setProperty("IsPlayable", "true")
                listitem.setArt({'icon': 'DefaultVideo.png'})
                xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)

            xbmcplugin.setContent(plugin_handle, 'videos')
            xbmcplugin.endOfDirectory(plugin_handle, True)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("megastreamer Error", str(e))
            xbmcplugin.endOfDirectory(plugin_handle, False)

    elif action == "play_public_file":
        # Stream file from a public folder or link
        folder_id = params.get("folder_id")
        file_id = params.get("file_id")
        folder_key = params.get("folder_key")
        
        slot = addon.getSetting("streaming_account")
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            client = get_mega_client_for_slot(addon, slot)
            
            if not folder_id:
                # Standalone public file link: reconstruct original MEGA url and route via session
                mega_url = f"https://mega.nz/file/{file_id}#{folder_key}"
                info = get_file_info(mega_url, {"User-Agent": "Mozilla/5.0"}, sid=client.sid)
                
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                filename = info["data"]["at"]["n"]
                offset = handle_resume_prompt(addon, filename)
                if offset < 0:
                    xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                    sys.exit(0)
                if offset > 0:
                    window = xbmcgui.Window(10000)
                    window.setProperty("megastreamer.resume_name", filename)
                    window.setProperty("megastreamer.resume_offset", str(offset))

                listitem = xbmcgui.ListItem(filename)
                init_and_play(mega_url, "Mozilla/5.0", listitem=listitem, plugin_handle=plugin_handle, sid=client.sid)
            else:
                # File inside a public shared folder
                files = client.get_public_folder_files(folder_id, folder_key)
                if file_id not in files:
                    raise ValueError("Datei nicht im freigegebenen Ordner gefunden.")
                file_node = files[file_id]
                direct_link_data = client.get_download_link(file_id, folder_handle=folder_id)
                
                key_hex = struct.pack('!4I', *file_node['k']).hex()
                iv_hex = struct.pack('!4I', *file_node['iv']).hex()

                xbmc.executebuiltin("Dialog.Close(busydialog)")
                filename = file_node['a']['n']
                offset = handle_resume_prompt(addon, filename)
                if offset < 0:
                    xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                    sys.exit(0)
                if offset > 0:
                    window = xbmcgui.Window(10000)
                    window.setProperty("megastreamer.resume_name", filename)
                    window.setProperty("megastreamer.resume_offset", str(offset))

                listitem = xbmcgui.ListItem(filename)
                subtitles = get_private_subtitle_streams(client, files, file_id, folder_handle=folder_id)
                init_and_play_private(
                    direct_url=direct_link_data['g'],
                    key_hex=key_hex,
                    iv_hex=iv_hex,
                    size=direct_link_data['s'],
                    name=filename,
                    listitem=listitem,
                    plugin_handle=plugin_handle,
                    subtitles=subtitles
                )
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("megastreamer Error", str(e))

    elif action == "play_all_public_folder":
        # Clear playlist, queue all files in the current folder path, start playing
        folder_id = params.get("folder_id")
        folder_key = params.get("folder_key")
        subfolder_id = params.get("subfolder_id")
        
        slot = addon.getSetting("streaming_account")
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            client = get_mega_client_for_slot(addon, slot)
            files = client.get_public_folder_files(folder_id, folder_key)
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            
            # Find the root node of this share (whose parent is not in files)
            root_node = None
            for node in files.values():
                if node.get('p') not in files:
                    root_node = node
                    break
            current_parent = subfolder_id if subfolder_id else (root_node['h'] if root_node else folder_id)
            folder_name = root_node['a']['n'] if root_node else "Shared Folder"
            
            # Find and sort all files in this level
            playable_nodes = []
            for handle, node in files.items():
                if node.get('p') == current_parent and node['t'] == 0:
                    name = node['a']['n'].lower()
                    extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                                  '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
                    if any(name.endswith(ext) for ext in extensions):
                        playable_nodes.append(node)
            
            # Sort by name
            playable_nodes.sort(key=lambda x: x['a']['n'].lower())
            
            if not playable_nodes:
                show_error("megastreamer", "Keine abspielbaren Mediendateien in diesem Ordner gefunden.")
                sys.exit(0)
                
            playlist = xbmc.PlayList(xbmc.PLAYLIST_VIDEO)
            playlist.clear()
            
            for node in playable_nodes:
                play_url = f"{plugin_url}?action=play_public_file&folder_id={folder_id}&file_id={node['h']}&folder_key={folder_key}"
                listitem = xbmcgui.ListItem(node['a']['n'])
                listitem.setProperty("IsPlayable", "true")
                listitem.setProperty("mega_folder", folder_name)
                listitem.setProperty("mega_name", node['a']['n'])
                listitem.setArt({'icon': 'DefaultVideo.png'})
                playlist.add(play_url, listitem)
                
            xbmc.Player().play(playlist)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("megastreamer Error", str(e))

    elif action == "connect_gdrive":
        xbmc.executebuiltin("Dialog.Close(addonsettings)")
        client_id, client_secret = get_gdrive_credentials(addon)
        profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        session_path = os.path.join(profile_path, 'gdrive_session.json')

        client = GoogleDriveClient(client_id, client_secret, session_path)
        if run_oauth_flow(client, addon):
            xbmc.executebuiltin("Container.Refresh")

    elif action == "disconnect_gdrive":
        xbmc.executebuiltin("Dialog.Close(addonsettings)")
        profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        session_path = os.path.join(profile_path, 'gdrive_session.json')
        client = GoogleDriveClient(session_path=session_path)
        client.clear_session()
        addon.setSetting("gdrive_enabled", "false")
        xbmcgui.Dialog().ok("Google Drive", addon.getLocalizedString(30067) or "Google Drive-Konto getrennt.")
        xbmc.executebuiltin("Container.Refresh")

    elif action == "connect_debrid":
        xbmc.executebuiltin("Dialog.Close(addonsettings)")
        service = params.get("service")
        from megastreamer.debrid_client import RealDebridClient, PremiumizeClient, AllDebridClient, EasyDebridClient, OffcloudClient
        if service == "realdebrid":
            client = RealDebridClient(addon)
        elif service == "premiumize":
            client = PremiumizeClient(addon)
        elif service == "alldebrid":
            client = AllDebridClient(addon)
        elif service == "easydebrid":
            client = EasyDebridClient(addon)
        elif service == "offcloud":
            client = OffcloudClient(addon)
        
        if client.authorize():
            xbmc.executebuiltin("Container.Refresh")
        else:
            addon.setSetting(f"{service}_enabled", "false")
            xbmc.executebuiltin("Container.Refresh")

    elif action == "disconnect_debrid":
        xbmc.executebuiltin("Dialog.Close(addonsettings)")
        service = params.get("service")
        from megastreamer.debrid_client import RealDebridClient, PremiumizeClient, AllDebridClient, EasyDebridClient, OffcloudClient
        if service == "realdebrid":
            client = RealDebridClient(addon)
        elif service == "premiumize":
            client = PremiumizeClient(addon)
        elif service == "alldebrid":
            client = AllDebridClient(addon)
        elif service == "easydebrid":
            client = EasyDebridClient(addon)
        elif service == "offcloud":
            client = OffcloudClient(addon)
            
        client.disconnect()
        xbmc.executebuiltin("Container.Refresh")

    elif action == "list_debrid":
        service = params.get("service")
        from megastreamer.debrid_client import RealDebridClient, PremiumizeClient, AllDebridClient, OffcloudClient
        
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            if service == "realdebrid":
                client = RealDebridClient(addon)
                items = client.get_user_cloud()
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                # Filter out active downloads and keep only ended ones
                valid_items = [item for item in items if item.get('ended')]
                # Sort alphabetically ascending by filename
                valid_items.sort(key=lambda x: x.get('filename', '').lower())
                for item in valid_items:
                    url = f"{plugin_url}?action=browse_debrid_torrent&service=realdebrid&torrent_id={item['id']}"
                    listitem = xbmcgui.ListItem(label=item['filename'])
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
                    
            elif service == "alldebrid":
                client = AllDebridClient(addon)
                items = client.get_user_cloud()
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                # Filter only finished/downloaded status code 4
                valid_items = [item for item in items if item.get('statusCode') == 4]
                # Sort alphabetically ascending by filename
                valid_items.sort(key=lambda x: x.get('filename', '').lower())
                for item in valid_items:
                    url = f"{plugin_url}?action=browse_debrid_torrent&service=alldebrid&torrent_id={item['id']}"
                    listitem = xbmcgui.ListItem(label=item['filename'])
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
                    
            elif service == "offcloud":
                client = OffcloudClient(addon)
                items = client.get_user_cloud()
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                # Filter only downloaded
                valid_items = [item for item in items if item.get('status') == 'downloaded']
                # Sort alphabetically ascending by fileName
                valid_items.sort(key=lambda x: x.get('fileName', '').lower())
                for item in valid_items:
                    url = f"{plugin_url}?action=browse_debrid_torrent&service=offcloud&torrent_id={item['requestId']}"
                    listitem = xbmcgui.ListItem(label=item['fileName'])
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
                    
            elif service == "premiumize":
                client = PremiumizeClient(addon)
                folder_id = params.get("folder_id")
                items = client.get_files(folder_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                
                # Separate folders and files
                folders = []
                files = []
                for item in items:
                    if item['type'] == 'folder':
                        folders.append(item)
                    else:
                        extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                                      '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
                        if any(item['name'].lower().endswith(ext) for ext in extensions):
                            files.append(item)
                            
                # Sort alphabetically ascending by name
                folders.sort(key=lambda x: x['name'].lower())
                files.sort(key=lambda x: x['name'].lower())
                
                for item in folders:
                    url = f"{plugin_url}?action=list_debrid&service=premiumize&folder_id={item['id']}"
                    listitem = xbmcgui.ListItem(label=item['name'])
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
                    
                for item in files:
                    url = f"{plugin_url}?action=play_debrid&service=premiumize&file_id={item['id']}&name={urllib.parse.quote_plus(item['name'])}"
                    listitem = xbmcgui.ListItem(label=item['name'])
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)
 
            xbmcplugin.setContent(plugin_handle, 'videos')
            xbmcplugin.endOfDirectory(plugin_handle, True)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Debrid Fehler", str(e))
            xbmcplugin.endOfDirectory(plugin_handle, False)
 
    elif action == "browse_debrid_torrent":
        service = params.get("service")
        torrent_id = params.get("torrent_id")
        from megastreamer.debrid_client import RealDebridClient, AllDebridClient, OffcloudClient
        
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                          '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
            
            if service == "realdebrid":
                client = RealDebridClient(addon)
                info = client.get_torrent_info(torrent_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                # Get files that are selected and have a link
                file_info = [i for i in info['files'] if i['selected']]
                links = info['links']
                # Create a list of tuples (filename, link) and sort them
                media_items = []
                for item, link in zip(file_info, links):
                    if any(item['path'].lower().endswith(ext) for ext in extensions):
                        filename = item['path'].split('/')[-1]
                        media_items.append((filename, link))
                # Sort alphabetically
                media_items.sort(key=lambda x: x[0].lower())
                for filename, link in media_items:
                    url = f"{plugin_url}?action=play_debrid&service=realdebrid&link={urllib.parse.quote_plus(link)}&name={urllib.parse.quote_plus(filename)}"
                    listitem = xbmcgui.ListItem(label=filename)
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)
                        
            elif service == "alldebrid":
                client = AllDebridClient(addon)
                info = client.get_torrent_info(torrent_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                # Flatten files and links
                from megastreamer.debrid_client import AllDebridClient as ADHelper
                files = ADHelper.flatten_magnet_files(info['files'])
                media_items = []
                for item in files:
                    if any(item['n'].lower().endswith(ext) for ext in extensions):
                        media_items.append((item['n'], item['l']))
                # Sort alphabetically
                media_items.sort(key=lambda x: x[0].lower())
                for name, link in media_items:
                    url = f"{plugin_url}?action=play_debrid&service=alldebrid&link={urllib.parse.quote_plus(link)}&name={urllib.parse.quote_plus(name)}"
                    listitem = xbmcgui.ListItem(label=name)
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)
                        
            elif service == "offcloud":
                client = OffcloudClient(addon)
                info = client.get_torrent_info(torrent_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                media_items = []
                for item in info['files']:
                    if any(item['path'].lower().endswith(ext) for ext in extensions):
                        filename = item['path'].split('/')[-1]
                        media_items.append((filename, item['url']))
                # Sort alphabetically
                media_items.sort(key=lambda x: x[0].lower())
                for filename, url_val in media_items:
                    url = f"{plugin_url}?action=play_debrid&service=offcloud&link={urllib.parse.quote_plus(url_val)}&name={urllib.parse.quote_plus(filename)}"
                    listitem = xbmcgui.ListItem(label=filename)
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)
 
            xbmcplugin.setContent(plugin_handle, 'videos')
            xbmcplugin.endOfDirectory(plugin_handle, True)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Debrid Fehler", str(e))
            xbmcplugin.endOfDirectory(plugin_handle, False)

    elif action == "play_debrid":
        service = params.get("service")
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            if service == "realdebrid":
                from megastreamer.debrid_client import RealDebridClient
                client = RealDebridClient(addon)
                link = params.get("link")
                stream_url = client.unrestrict_link(link)
            elif service == "alldebrid":
                from megastreamer.debrid_client import AllDebridClient
                client = AllDebridClient(addon)
                link = params.get("link")
                stream_url = client.unrestrict_link(link)
            elif service == "offcloud":
                # Link is already unrestricted/direct
                stream_url = params.get("link")
            elif service == "premiumize":
                from megastreamer.debrid_client import PremiumizeClient
                client = PremiumizeClient(addon)
                file_id = params.get("file_id")
                details = client.get_details(file_id)
                stream_url = details.get('stream_link') or details.get('link')
                
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            if not stream_url:
                raise ValueError("Stream URL konnte nicht generiert werden.")
                
            filename = params.get("name") or "video.mp4"
            offset = handle_resume_prompt(addon, filename)
            if offset < 0:
                xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                sys.exit(0)
            if offset > 0:
                window = xbmcgui.Window(10000)
                window.setProperty("megastreamer.resume_name", filename)
                window.setProperty("megastreamer.resume_offset", str(offset))

            # Play directly using standard Kodi Player
            listitem = xbmcgui.ListItem(path=stream_url)
            xbmcplugin.setResolvedUrl(plugin_handle, True, listitem)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Debrid Fehler", str(e))

    elif action == "list_gdrive":
        folder_id = params.get("folder_id", "root")

        client_id, client_secret = get_gdrive_credentials(addon)
        profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        session_path = os.path.join(profile_path, 'gdrive_session.json')

        client = GoogleDriveClient(client_id, client_secret, session_path)

        if not client.is_authenticated():
            confirm = xbmcgui.Dialog().yesno(
                "Google Drive",
                "Ihr Google-Konto ist noch nicht verbunden.\n"
                "Möchten Sie die Verbindung jetzt herstellen?"
            )
            if confirm:
                run_oauth_flow(client, addon)
            xbmcplugin.endOfDirectory(plugin_handle, False)
            sys.exit(0)

        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            folders, playable_files = client.list_files(folder_id)
            xbmc.executebuiltin("Dialog.Close(busydialog)")

            for folder in folders:
                url = f"{plugin_url}?action=list_gdrive&folder_id={folder['id']}"
                listitem = xbmcgui.ListItem(label=folder['name'])
                listitem.setArt({'icon': 'DefaultFolder.png'})
                xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)

            for file in playable_files:
                url = f"{plugin_url}?action=play_gdrive&file_id={file['id']}"
                listitem = xbmcgui.ListItem(label=file['name'])
                listitem.setProperty("IsPlayable", "true")
                listitem.setArt({'icon': 'DefaultVideo.png'})

                if file.get("size"):
                    try:
                        size_bytes = int(file["size"])
                        listitem.setInfo('video', {'size': size_bytes})
                    except ValueError:
                        pass

                xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)

            xbmcplugin.setContent(plugin_handle, 'videos')
            xbmcplugin.endOfDirectory(plugin_handle, True)
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Google Drive Fehler", str(e))
            xbmcplugin.endOfDirectory(plugin_handle, False)

    elif action == "play_gdrive":
        file_id = params.get("file_id")
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            client_id, client_secret = get_gdrive_credentials(addon)
            profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
            session_path = os.path.join(profile_path, 'gdrive_session.json')

            client = GoogleDriveClient(client_id, client_secret, session_path)
            metadata = client.get_file_metadata(file_id)
            name = metadata.get("name", "video.mp4")

            xbmc.executebuiltin("Dialog.Close(busydialog)")
            offset = handle_resume_prompt(addon, name)
            if offset < 0:
                xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                sys.exit(0)
            if offset > 0:
                window = xbmcgui.Window(10000)
                window.setProperty("megastreamer.resume_name", name)
                window.setProperty("megastreamer.resume_offset", str(offset))

            listitem = xbmcgui.ListItem(name)
            init_and_play_gdrive(
                file_id=file_id,
                name=name,
                listitem=listitem,
                plugin_handle=plugin_handle
            )
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("Google Drive Fehler", str(e))

    elif action == "list_gofile":
        folder_id = params.get("folder_id")
        if not folder_id:
            folders = load_gofile_folders(addon)
            
            url_add = f"{plugin_url}?action=add_gofile_folder"
            lbl_add = addon.getLocalizedString(30124) or "[COLOR green]+ GoFile-Ordner hinzufügen[/COLOR]"
            listitem = xbmcgui.ListItem(label=lbl_add)
            listitem.setArt({'icon': 'DefaultFolder.png'})
            xbmcplugin.addDirectoryItem(plugin_handle, url_add, listitem, False)
            
            for f in folders:
                url_folder = f"{plugin_url}?action=list_gofile&folder_id={f['id']}"
                listitem = xbmcgui.ListItem(label=f['name'])
                listitem.setArt({'icon': 'DefaultFolder.png'})
                
                lbl_del = addon.getLocalizedString(30126) or "Ordner entfernen"
                cmd_del = f"RunPlugin({plugin_url}?action=remove_gofile_folder&folder_id={f['id']})"
                listitem.addContextMenuItems([(lbl_del, cmd_del)])
                
                xbmcplugin.addDirectoryItem(plugin_handle, url_folder, listitem, True)
                
            xbmcplugin.setContent(plugin_handle, 'videos')
            xbmcplugin.endOfDirectory(plugin_handle, True)
            
        else:
            xbmc.executebuiltin("ActivateWindow(busydialog)")
            try:
                from megastreamer.gofile import GofileClient
                client = GofileClient(addon)
                data = client.get_folder_contents(folder_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")

                subfolders = []
                playable_files = []

                children = data.get("children", {})
                for child_id, node in children.items():
                    if node.get("type") == "folder":
                        subfolders.append(node)
                    else:
                        name_lower = node.get("name", "").lower()
                        extensions = ['.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.mpg', '.mpeg', '.m4v',
                                      '.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac']
                        if any(name_lower.endswith(ext) for ext in extensions):
                            playable_files.append(node)

                subfolders.sort(key=lambda x: x.get("name", "").lower())
                playable_files.sort(key=lambda x: x.get("name", "").lower())

                for node in subfolders:
                    clean_folder_name = urllib.parse.unquote(node.get("name", ""))
                    url = f"{plugin_url}?action=list_gofile&folder_id={node['id']}"
                    listitem = xbmcgui.ListItem(label=clean_folder_name)
                    listitem.setArt({'icon': 'DefaultFolder.png'})
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)

                for node in playable_files:
                    raw_name = node.get("name", "")
                    clean_name = urllib.parse.unquote(raw_name)
                    url = f"{plugin_url}?action=play_gofile&url={urllib.parse.quote_plus(node['link'])}&name={urllib.parse.quote_plus(clean_name)}"
                    listitem = xbmcgui.ListItem(label=clean_name)
                    listitem.setProperty("IsPlayable", "true")
                    listitem.setArt({'icon': 'DefaultVideo.png'})
                    if node.get("size"):
                         try:
                              listitem.setInfo('video', {'size': int(node["size"])})
                         except ValueError:
                              pass
                    xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, False)

                xbmcplugin.setContent(plugin_handle, 'videos')
                xbmcplugin.endOfDirectory(plugin_handle, True)
            except Exception as e:
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                show_error("GoFile Fehler", str(e))
                xbmcplugin.endOfDirectory(plugin_handle, False)

    elif action == "add_gofile_folder":
        dialog = xbmcgui.Dialog()
        prompt = addon.getLocalizedString(30125) or "GoFile Link oder Ordner-ID eingeben (z.B. d/w8OklL - 'https://gofile.io/' kann weggelassen werden):"
        gofile_url = dialog.input(prompt)
        if gofile_url:
            gofile_url = gofile_url.strip()
            if "gofile.io/" in gofile_url:
                folder_id = gofile_url.split("gofile.io/")[-1].strip("/")
            else:
                folder_id = gofile_url
                
            xbmc.executebuiltin("ActivateWindow(busydialog)")
            try:
                from megastreamer.gofile import GofileClient
                client = GofileClient(addon)
                data = client.get_folder_contents(folder_id)
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                
                folder_name = urllib.parse.unquote(data.get("name") or f"GoFile Ordner {folder_id}")
                
                folders = load_gofile_folders(addon)
                if not any(f['id'] == folder_id for f in folders):
                    folders.append({"id": folder_id, "name": folder_name})
                    save_gofile_folders(addon, folders)
                    dialog.notification("GoFile", addon.getLocalizedString(30127) or "GoFile-Ordner hinzugefügt")
                    
                xbmc.executebuiltin("Container.Refresh")
            except Exception as e:
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                show_error("GoFile Fehler", str(e))

    elif action == "remove_gofile_folder":
        folder_id = params.get("folder_id")
        if folder_id:
            folders = load_gofile_folders(addon)
            folders = [f for f in folders if f['id'] != folder_id]
            save_gofile_folders(addon, folders)
            xbmc.executebuiltin("Container.Refresh")

    elif action == "play_gofile":
        gofile_url = params.get("url")
        name = urllib.parse.unquote(params.get("name") or "video.mp4")
        xbmc.executebuiltin("ActivateWindow(busydialog)")
        try:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            offset = handle_resume_prompt(addon, name)
            if offset < 0:
                xbmcplugin.setResolvedUrl(plugin_handle, False, xbmcgui.ListItem())
                sys.exit(0)
            if offset > 0:
                window = xbmcgui.Window(10000)
                window.setProperty("megastreamer.resume_name", name)
                window.setProperty("megastreamer.resume_offset", str(offset))

            listitem = xbmcgui.ListItem(name)
            init_and_play_gofile(
                gofile_url=gofile_url,
                name=name,
                listitem=listitem,
                plugin_handle=plugin_handle
            )
        except Exception as e:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            show_error("GoFile Fehler", str(e))

    elif action == "link_transfer":
        xbmc.executebuiltin("Dialog.Close(busydialog)")
        ip = get_local_ip()
        port = 15432
        
        server = None
        try:
            server = HTTPServer(('0.0.0.0', port), LinkTransferHTTPHandler)
            server_thread = threading.Thread(target=server.serve_forever)
            server_thread.daemon = True
            server_thread.start()
            xbmc.log(f"[megastreamer] Temporary link transfer server started on port {port}", xbmc.LOGINFO)
        except Exception as e:
            xbmc.log(f"[megastreamer] Failed to start temporary link transfer server: {e}", xbmc.LOGERROR)
            try:
                port = 15433
                server = HTTPServer(('0.0.0.0', port), LinkTransferHTTPHandler)
                server_thread = threading.Thread(target=server.serve_forever)
                server_thread.daemon = True
                server_thread.start()
            except Exception as ex:
                show_error("Server Fehler", f"Konnte Webserver nicht starten: {ex}")
                sys.exit(0)
                
        profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        if not xbmcvfs.exists(profile_path):
            xbmcvfs.mkdir(profile_path)
            
        qr_path = os.path.join(profile_path, 'qrcode.png')
        white_bmp = os.path.join(profile_path, 'white_temp.bmp')
        
        try:
            with open(white_bmp, 'wb') as f:
                f.write(make_1x1_bmp(b'\xff\xff\xff'))
        except Exception as e:
            xbmc.log(f"[megastreamer] Error writing temporary BMPs: {e}", xbmc.LOGERROR)
            
        url_to_encode = f"http://{ip}:{port}/"
        qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={urllib.parse.quote(url_to_encode)}"
        
        dialog_prog = xbmcgui.DialogProgress()
        dialog_prog.create("MegaStreamer", addon.getLocalizedString(30208) or "Generating QR code...")
        try:
            urllib.request.urlretrieve(qr_url, qr_path)
        except Exception as e:
            xbmc.log(f"[megastreamer] Failed to download QR code: {e}", xbmc.LOGERROR)
            
        dialog_prog.close()
        
        xbmcgui.Window(10000).setProperty("megastreamer.shared_text", "")
        
        dialog = LinkTransferWindow(
            ip=ip,
            port=port,
            qr_path=qr_path,
            white_bmp=white_bmp
        )
        
        updater = UIUpdaterThread(dialog)
        updater.daemon = True
        updater.start()
        
        dialog.doModal()
        
        updater.running = False
        if server:
            server.shutdown()
            server.server_close()
            xbmc.log("[megastreamer] Temporary link transfer server stopped.", xbmc.LOGINFO)
            
        for temp_file in [white_bmp]:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except Exception:
                    pass
                    
        if dialog.imported:
            shared_text = xbmcgui.Window(10000).getProperty("megastreamer.shared_text")
            if shared_text.strip():
                xbmc.executebuiltin("ActivateWindow(busydialog)")
                try:
                    mega_count, gofile_count = process_shared_text(addon, shared_text)
                    xbmc.executebuiltin("Dialog.Close(busydialog)")
                    
                    msg = []
                    if mega_count > 0:
                        msg.append((addon.getLocalizedString(30209) or "{0} MEGA link(s) successfully imported.").format(mega_count))
                    if gofile_count > 0:
                        msg.append((addon.getLocalizedString(30210) or "{0} GoFile folder(s) successfully imported.").format(gofile_count))
                    if not msg:
                        msg.append(addon.getLocalizedString(30211) or "No new links found (they might have been imported already).")
                        
                    xbmcgui.Dialog().ok(addon.getLocalizedString(30212) or "Import completed", "\n".join(msg))
                    xbmc.executebuiltin("Container.Refresh")
                except Exception as ex:
                    xbmc.executebuiltin("Dialog.Close(busydialog)")
                    show_error(addon.getLocalizedString(30213) or "Import error", str(ex))

    else:
        # Default main root menu
        addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))
        media_path = os.path.join(addon_path, 'resources', 'media')
        
        # 1. MEGA Accounts (Private Clouds)
        streaming_slot = addon.getSetting("streaming_account") or "1"
        
        # Check if the chosen streaming account is configured with email
        streaming_slot_str = "" if streaming_slot == "1" else f"_{streaming_slot}"
        has_streaming_acct = bool(addon.getSetting(f"megaemail{streaming_slot_str}").strip())
        
        for slot in ["1", "2", "3", "4", "5"]:
            enabled_setting = "megaenabled" if slot == "1" else f"megaenabled_{slot}"
            megaenabled_val = addon.getSetting(enabled_setting)
            
            # An account is ONLY browseable if megaenabled_X is explicitly "true"
            is_enabled = (megaenabled_val == "true")
            
            if is_enabled:
                name_setting = "meganame" if slot == "1" else f"meganame_{slot}"
                custom_name = addon.getSetting(name_setting)
                if not custom_name:
                    custom_name = f"Account {slot}"
                
                # Check if it's the primary streaming account
                is_streaming = (slot == streaming_slot)
                suffix = "*" if is_streaming else ""
                lbl_priv = f"{custom_name} Cloud Drive{suffix}"
                
                url_priv = f"{plugin_url}?action=list_private&slot={slot}"
                listitem = xbmcgui.ListItem(label=lbl_priv)
                listitem.setArt({'icon': os.path.join(media_path, 'my_mega_cloud.png')})
                xbmcplugin.addDirectoryItem(plugin_handle, url_priv, listitem, True)

        # 1.5 Google Drive (if enabled)
        if addon.getSetting("gdrive_enabled") == "true":
            url_gdrive = f"{plugin_url}?action=list_gdrive"
            lbl_gdrive = addon.getLocalizedString(30068) or "Mein Google Drive"
            listitem = xbmcgui.ListItem(label=lbl_gdrive)
            listitem.setArt({'icon': os.path.join(media_path, 'my_gdrive_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url_gdrive, listitem, True)

        # 1.5.5 GoFile Cloud Drive (if enabled)
        if addon.getSetting("gofile_enabled") == "true":
            url_gofile = f"{plugin_url}?action=list_gofile"
            lbl_gofile = addon.getLocalizedString(30122) or "Mein GoFile Cloud Drive"
            listitem = xbmcgui.ListItem(label=lbl_gofile)
            listitem.setArt({'icon': os.path.join(media_path, 'my_gofile_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url_gofile, listitem, True)

        # 1.6 Premium Debrid Services
        # Real-Debrid
        if addon.getSetting("realdebrid_enabled") == "true" and addon.getSetting("realdebrid_token"):
            username = addon.getSetting("realdebrid_username") or "Real-Debrid"
            url = f"{plugin_url}?action=list_debrid&service=realdebrid"
            listitem = xbmcgui.ListItem(label=f"Real-Debrid ({username})")
            listitem.setArt({'icon': os.path.join(media_path, 'my_realdebrid_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
            
        # Premiumize.me
        if addon.getSetting("premiumize_enabled") == "true" and addon.getSetting("premiumize_token"):
            username = addon.getSetting("premiumize_username") or "Premiumize"
            url = f"{plugin_url}?action=list_debrid&service=premiumize"
            listitem = xbmcgui.ListItem(label=f"Premiumize.me ({username})")
            listitem.setArt({'icon': os.path.join(media_path, 'my_premiumize_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
            
        # AllDebrid
        if addon.getSetting("alldebrid_enabled") == "true" and addon.getSetting("alldebrid_token"):
            username = addon.getSetting("alldebrid_username") or "AllDebrid"
            url = f"{plugin_url}?action=list_debrid&service=alldebrid"
            listitem = xbmcgui.ListItem(label=f"AllDebrid ({username})")
            listitem.setArt({'icon': os.path.join(media_path, 'my_alldebrid_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)
            
        # Offcloud
        if addon.getSetting("offcloud_enabled") == "true" and addon.getSetting("offcloud_token"):
            username = addon.getSetting("offcloud_username") or "Offcloud"
            url = f"{plugin_url}?action=list_debrid&service=offcloud"
            listitem = xbmcgui.ListItem(label=f"Offcloud ({username})")
            listitem.setArt({'icon': os.path.join(media_path, 'my_offcloud_cloud.png')})
            xbmcplugin.addDirectoryItem(plugin_handle, url, listitem, True)

        
        # 1.8 Link-Kopplung (Local Link Transfer)
        url_transfer = f"{plugin_url}?action=link_transfer"
        lbl_transfer = "[COLOR cyan]Link-Transfer[/COLOR]"
        listitem = xbmcgui.ListItem(label=lbl_transfer)
        listitem.setArt({'icon': os.path.join(media_path, 'link_transfer.png')})
        xbmcplugin.addDirectoryItem(plugin_handle, url_transfer, listitem, False)

        # 2. Import Links from Text File
        url_file = f"{plugin_url}?action=import_file"
        lbl_file = addon.getLocalizedString(30042) or "MEGA Links aus Textdatei importieren"
        listitem = xbmcgui.ListItem(label=lbl_file)
        listitem.setArt({'icon': os.path.join(media_path, 'import_mega_links.png')})
        xbmcplugin.addDirectoryItem(plugin_handle, url_file, listitem, False)
        
        # 3. List Imported Items
        url_list_imp = f"{plugin_url}?action=list_imported"
        lbl_list_imp = addon.getLocalizedString(30023) or "Importierte MEGA Links & Ordner"
        listitem = xbmcgui.ListItem(label=lbl_list_imp)
        listitem.setArt({'icon': os.path.join(media_path, 'imported_mega_links.png')})
        xbmcplugin.addDirectoryItem(plugin_handle, url_list_imp, listitem, True)
        
        xbmcplugin.endOfDirectory(plugin_handle, True)
