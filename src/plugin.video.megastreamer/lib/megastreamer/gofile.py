import os
import json
import time
import hashlib
import re
import requests
import xbmc
import xbmcvfs

class GofileClient:
    def __init__(self, addon):
        self.addon = addon
        self.profile_path = xbmcvfs.translatePath(addon.getAddonInfo('profile'))
        self.session_path = os.path.join(self.profile_path, 'gofile_session.json')
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.session = requests.Session()
        self.token = None
        
        # Default-Salz (Schiene 2)
        self.salt = "g4f8fd9f12h14g"
        
        # 1. Premium-Token aus den Einstellungen laden (Schiene 1)
        self.is_premium = bool(self.addon.getSetting("gofile_token").strip())
        
        # 2. Cached Salz & Gast-Token laden (Schiene 2)
        self._load_cached_guest_session()
        
        # 3. Custom-Salz vom Nutzer eingetragen (höchste Priorität vor Standard und Cache!)
        self.custom_salt = self.addon.getSetting("gofile_salt").strip()
        if self.custom_salt:
            self.salt = self.custom_salt
            
        self.addon.setSetting('active_gofile_salt', self.salt)
            
        # Falls Premium-Token vorhanden, ueberschreibt dieser den geladenen Gast-Token
        if self.is_premium:
            self.token = self.addon.getSetting("gofile_token").strip()

    def _load_cached_guest_session(self):
        if os.path.exists(self.session_path):
            try:
                with open(self.session_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.token = data.get('token')
                    self.salt = data.get('salt', "g4f8fd9f12h14g")
            except Exception:
                pass

    def _save_guest_session(self):
        if not xbmcvfs.exists(self.profile_path):
            xbmcvfs.mkdir(self.profile_path)
        try:
            with open(self.session_path, 'w', encoding='utf-8') as f:
                json.dump({'token': self.token, 'salt': self.salt}, f)
        except Exception as e:
            xbmc.log(f"[megastreamer] Gofile: Error saving guest session: {e}", xbmc.LOGERROR)

    def _create_guest_account(self):
        xbmc.log("[megastreamer] Gofile: Creating guest account...", xbmc.LOGINFO)
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://gofile.io/",
            "Origin": "https://gofile.io",
            "Connection": "keep-alive"
        }
        try:
            r = self.session.post("https://api.gofile.io/accounts", json={}, headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            if res.get('status') == 'ok' and 'data' in res:
                self.token = res['data']['token']
                self._save_guest_session()
                return self.token
        except Exception as e:
            xbmc.log(f"[megastreamer] Gofile: Guest account creation failed: {e}", xbmc.LOGERROR)
        return None

    def _fetch_salt_from_github(self, folder_id):
        """Geniales, dezentrales Self-Healing zur dynamischen Salz-Ermittlung.
        Prüft Quellen nach Aktualität auf GitHub und validiert gefundene Salze live,
        um "Zitronen" (ungültige Salze) auszuschließen.
        """
        raw_id = folder_id.rstrip("/").split("/")[-1] if "/" in folder_id else folder_id
        xbmc.log("[megastreamer] Gofile: Salz abgelaufen. Starte GitHub-basiertes Self-Healing...", xbmc.LOGINFO)
        headers = {"User-Agent": self.user_agent}
        
        sources = [
            {
                "repo": "Lysagxra/GoFileDownloader",
                "file": "src/config.py",
                "regexes": [r"TOKEN_SECRET\s*=\s*[\"']([a-z0-9]{14})[\"']"]
            },
            {
                "repo": "ltsdw/gofile-downloader",
                "file": "gofile-downloader.py",
                "regexes": [
                    r"::([a-z0-9]{14})[\"']",
                    r"websiteToken\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"wt\s*=\s*[\"']([a-z0-9]{14})[\"']"
                ]
            },
            {
                "repo": "ewigl/gofile-enhanced",
                "file": "gofile-enhanced.user.js",
                "regexes": [
                    r"websiteToken\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"wt\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"['\"]([a-z0-9]{14})['\"]"
                ]
            },
            {
                "repo": "gnomegl/gofile-get",
                "file": "gofile-get",
                "regexes": [
                    r"websiteToken\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"wt\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"['\"]([a-z0-9]{14})['\"]"
                ]
            },
            {
                "repo": "Iulian-Liviu/gofile-cli",
                "file": "src/GofileClient.cs",
                "regexes": [
                    r"websiteToken\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"wt\s*=\s*[\"']([a-z0-9]{14})[\"']",
                    r"['\"]([a-z0-9]{14})['\"]"
                ]
            }
        ]

        # 1. Ermittle Aktualität (Recency) der Repositories via GitHub API
        recency = {}
        for source in sources:
            repo = source["repo"]
            api_url = f"https://api.github.com/repos/{repo}"
            try:
                r = self.session.get(api_url, headers=headers, timeout=4)
                if r.status_code == 200:
                    data = r.json()
                    pushed_time = data.get("pushed_at") or data.get("updated_at")
                    if pushed_time:
                        recency[repo] = pushed_time
                        xbmc.log(f"[megastreamer] Gofile Recency: {repo} wurde zuletzt aktualisiert am {pushed_time}", xbmc.LOGINFO)
            except Exception as e:
                xbmc.log(f"[megastreamer] Gofile Recency: Konnte Aktualität für {repo} nicht bestimmen: {e}", xbmc.LOGDEBUG)

        # Sortiere nach Aktualität (ISO-Zeitstempel-Zeichenketten-Vergleich)
        # Repos ohne API-Antwort werden ans Ende sortiert
        sorted_sources = sorted(
            sources,
            key=lambda x: recency.get(x["repo"], ""),
            reverse=True
        )

        xbmc.log(f"[megastreamer] Gofile: Priorisierte Reihenfolge der Quellen: {[s['repo'] for s in sorted_sources]}", xbmc.LOGINFO)

        # 2. Durchlaufe die Quellen und prüfe gefundene Salze live
        for source in sorted_sources:
            repo = source["repo"]
            filename = source["file"]
            raw_url = f"https://raw.githubusercontent.com/{repo}/main/{filename}"
            
            # Falls main nicht existiert, versuchen wir master als Fallback
            urls_to_try = [raw_url, f"https://raw.githubusercontent.com/{repo}/master/{filename}"]
            
            for url in urls_to_try:
                try:
                    xbmc.log(f"[megastreamer] Gofile: Abfrage von {url}...", xbmc.LOGINFO)
                    r = self.session.get(url, headers=headers, timeout=10)
                    if r.status_code != 200:
                        continue
                    
                    text = r.text
                    candidates = []
                    for regex in source["regexes"]:
                        matches = re.findall(regex, text)
                        for match in matches:
                            if match not in candidates:
                                candidates.append(match)
                    
                    # Validierung der Kandidaten live am aktuellen Ordner
                    for salt_cand in candidates:
                        xbmc.log(f"[megastreamer] Gofile: Teste Salz-Kandidat '{salt_cand}' aus {repo}...", xbmc.LOGINFO)
                        
                        # Generiere Test-Token
                        test_token = self._generate_website_token(self.token, salt=salt_cand)
                        
                        test_headers = {
                            "User-Agent": self.user_agent,
                            "Authorization": f"Bearer {self.token}",
                            "Referer": "https://gofile.io/",
                            "Origin": "https://gofile.io",
                            "X-Website-Token": test_token,
                            "X-BL": "en-US"
                        }
                        
                        test_url = f"https://api.gofile.io/contents/{raw_id}"
                        try:
                            tr = self.session.get(test_url, headers=test_headers, timeout=10)
                            if tr.status_code == 200:
                                tres = tr.json()
                                if tres.get('status') != 'error-unauthorized':
                                    # Erfolg! Das Salz ist valide!
                                    xbmc.log(f"[megastreamer] Gofile: Live-Validierung erfolgreich! Gefundenes Salz '{salt_cand}' aus {repo} ist valide.", xbmc.LOGINFO)
                                    self.salt = salt_cand
                                    self._save_guest_session()
                                    self.addon.setSetting('active_gofile_salt', self.salt)
                                    return True
                                else:
                                    xbmc.log(f"[megastreamer] Gofile: Kandidat '{salt_cand}' aus {repo} ist eine Zitrone (API meldet unauthorized).", xbmc.LOGWARNING)
                            else:
                                xbmc.log(f"[megastreamer] Gofile: Kandidat '{salt_cand}' aus {repo} fehlgeschlagen mit Status {tr.status_code}.", xbmc.LOGWARNING)
                        except Exception as e:
                            xbmc.log(f"[megastreamer] Gofile: Validierungsfehler bei Kandidat '{salt_cand}' aus {repo}: {e}", xbmc.LOGWARNING)
                            
                except Exception as e:
                    xbmc.log(f"[megastreamer] Gofile: Fehler beim Abrufen der Quelle {url}: {e}", xbmc.LOGWARNING)

        xbmc.log("[megastreamer] Gofile: Self-Healing konnte kein funktionierendes Salz aus allen Quellen ermitteln.", xbmc.LOGERROR)
        return False

    def _generate_website_token(self, token, lang="en-US", salt=None):
        target_salt = salt if salt is not None else self.salt
        time_slot = int(time.time() / 14400)
        data = f"{self.user_agent}::{lang}::{token}::{time_slot}::{target_salt}"
        return hashlib.sha256(data.encode()).hexdigest()

    def get_folder_contents(self, folder_id, retry=True, is_healing_attempt=False):
        raw_id = folder_id.rstrip("/").split("/")[-1] if "/" in folder_id else folder_id
        if not self.token:
            if self.is_premium:
                raise ValueError("Eingetragenes Premium-Token ist leer oder ungültig.")
            self.token = self._create_guest_account()
            if not self.token:
                raise ValueError("GoFile Gast-Account konnte nicht erstellt werden.")

        headers = {
            "User-Agent": self.user_agent,
            "Authorization": f"Bearer {self.token}",
            "Referer": "https://gofile.io/",
            "Origin": "https://gofile.io"
        }
        
        if not self.is_premium:
            headers["X-Website-Token"] = self._generate_website_token(self.token)
            headers["X-BL"] = "en-US"

        url = f"https://api.gofile.io/contents/{raw_id}"
        
        try:
            r = self.session.get(url, headers=headers, timeout=15)
            
            # Fehlerbehandlung bei abgelaufenem Gast-Token
            if r.status_code == 401 and not self.is_premium and retry:
                self.token = None
                self._save_guest_session()
                return self.get_folder_contents(folder_id, retry=False)

            r.raise_for_status()
            res = r.json()
            
            if res.get('status') == 'ok':
                return res['data']
                
            # Falls das Salz abgelaufen ist, meldet GoFile 'error-unauthorized'
            elif res.get('status') == 'error-unauthorized' and not self.is_premium and not is_healing_attempt:
                xbmc.log("[megastreamer] Gofile: API returned error-unauthorized. Triggering Self-Healing...", xbmc.LOGWARNING)
                
                # Wenn wir ein Custom-Salt verwendet haben und dieses gescheitert ist, weisen wir darauf hin
                if self.custom_salt and self.salt == self.custom_salt:
                    xbmc.log("[megastreamer] Gofile: Custom salt from settings failed validation. Falling back to dynamic online recovery...", xbmc.LOGWARNING)
                
                if self._fetch_salt_from_github(folder_id):
                    # Mit neuem Salz erneut versuchen
                    return self.get_folder_contents(folder_id, retry=True, is_healing_attempt=True)
                else:
                    raise ValueError("Website-Token ungültig. Salz-Update fehlgeschlagen.")
                    
            elif res.get('status') == 'error-notPremium':
                raise ValueError("Dieser Link erfordert ein Premium-Token in den Einstellungen.")
            else:
                raise ValueError(res.get('status') or "Unerwartete API-Antwort von GoFile.")
        except Exception as e:
            xbmc.log(f"[megastreamer] Gofile API Error: {e}", xbmc.LOGERROR)
            raise
