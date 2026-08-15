import requests
import time
import xbmc
import xbmcaddon
import xbmcgui

# Base URLs and Configuration Constants
RD_CLIENT_ID = 'X245A4XAIBGVM'

class DebridServiceError(Exception):
    pass

class RealDebridClient:
    def __init__(self, addon):
        self.addon = addon
        self.token = addon.getSetting("realdebrid_token")
        self.session = requests.Session()

    def _request(self, method, url, params=None, data=None):
        if not self.token:
            return None
        
        full_url = f"https://app.real-debrid.com/rest/1.0/{url}"
        self.session.headers['Authorization'] = f"Bearer {self.token}"
        try:
            r = self.session.request(method, full_url, params=params, data=data, timeout=15)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            xbmc.log(f"[megastreamer] Real-Debrid API Error: {e}", xbmc.LOGERROR)
            return None

    def authorize(self):
        api_key = xbmcgui.Dialog().input("Geben Sie Ihren Real-Debrid API-Token ein:")
        if not api_key:
            return False
            
        headers = {'Authorization': f"Bearer {api_key}"}
        try:
            r = requests.get("https://app.real-debrid.com/rest/1.0/user", headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            username = res['username']

            self.addon.setSetting("realdebrid_token", api_key)
            self.addon.setSetting("realdebrid_username", username)
            xbmcgui.Dialog().ok("Real-Debrid", f"Erfolgreich autorisiert! Benutzername: {username}")
            return True
        except Exception as e:
            xbmcgui.Dialog().ok("Real-Debrid Fehler", f"Verbindung fehlgeschlagen: {e}")
        return False

    def disconnect(self):
        self.addon.setSetting("realdebrid_token", "")
        self.addon.setSetting("realdebrid_username", "")
        xbmcgui.Dialog().ok("Real-Debrid", "Konto erfolgreich getrennt.")

    def get_user_cloud(self):
        return self._request('get', 'torrents?limit=500') or []

    def get_torrent_info(self, torrent_id):
        return self._request('get', f'torrents/info/{torrent_id}')

    def unrestrict_link(self, link):
        data = {'link': link}
        res = self._request('post', 'unrestrict/link', data=data)
        if res and 'download' in res:
            return res['download']
        return None


class PremiumizeClient:
    def __init__(self, addon):
        self.addon = addon
        self.token = addon.getSetting("premiumize_token")
        self.session = requests.Session()

    def _request(self, method, url, params=None, data=None):
        if not self.token:
            return None
        
        full_url = f"https://www.premiumize.me/api/{url}"
        headers = {'Authorization': f"Bearer {self.token}"}
        try:
            r = self.session.request(method, full_url, params=params, data=data, headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            if res.get('status') == 'error':
                xbmc.log(f"[megastreamer] Premiumize Error message: {res.get('message')}", xbmc.LOGWARNING)
                return None
            return res
        except Exception as e:
            xbmc.log(f"[megastreamer] Premiumize API Error: {e}", xbmc.LOGERROR)
            return None

    def authorize(self):
        api_key = xbmcgui.Dialog().input("Geben Sie Ihren Premiumize.me API-Key ein:")
        if not api_key:
            return False
            
        headers = {'Authorization': f"Bearer {api_key}"}
        try:
            r = requests.get("https://www.premiumize.me/api/account/info", headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            if res.get('status') == 'error':
                raise ValueError(res.get('message') or "Ungültiger Key.")
            customer_id = res['customer_id']

            self.addon.setSetting("premiumize_token", api_key)
            self.addon.setSetting("premiumize_username", str(customer_id))
            xbmcgui.Dialog().ok("Premiumize.me", f"Erfolgreich autorisiert! Kundennummer: {customer_id}")
            return True
        except Exception as e:
            xbmcgui.Dialog().ok("Premiumize.me Fehler", f"Verbindung fehlgeschlagen: {e}")
        return False

    def disconnect(self):
        self.addon.setSetting("premiumize_token", "")
        self.addon.setSetting("premiumize_username", "")
        xbmcgui.Dialog().ok("Premiumize.me", "Konto erfolgreich getrennt.")

    def get_files(self, folder_id=None):
        url = "folder/list"
        if folder_id:
            url += f"?id={folder_id}"
        res = self._request('get', url)
        if res:
            return res.get('content', [])
        return []

    def get_details(self, item_id):
        return self._request('post', 'item/details', data={'id': item_id})


class AllDebridClient:
    def __init__(self, addon):
        self.addon = addon
        self.token = addon.getSetting("alldebrid_token")
        self.session = requests.Session()

    def _request(self, method, url, params=None, data=None):
        if not self.token:
            return None
        
        full_url = f"https://api.alldebrid.com/{url}"
        self.session.headers['Authorization'] = f"Bearer {self.token}"
        try:
            r = self.session.request(method, full_url, params=params, data=data, timeout=15)
            r.raise_for_status()
            res = r.json()
            if res.get('status') == 'success' and 'data' in res:
                return res['data']
            return None
        except Exception as e:
            xbmc.log(f"[megastreamer] AllDebrid API Error: {e}", xbmc.LOGERROR)
            return None

    def authorize(self):
        api_key = xbmcgui.Dialog().input("Geben Sie Ihren AllDebrid API-Key ein:")
        if not api_key:
            return False
            
        headers = {'Authorization': f"Bearer {api_key}"}
        try:
            r = requests.get("https://api.alldebrid.com/v4/user?agent=megastreamer", headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            if res.get('status') != 'success' or 'data' not in res:
                raise ValueError("Ungültiger Key.")
            username = res['data']['user']['username']

            self.addon.setSetting("alldebrid_token", api_key)
            self.addon.setSetting("alldebrid_username", username)
            xbmcgui.Dialog().ok("AllDebrid", f"Erfolgreich autorisiert! Benutzername: {username}")
            return True
        except Exception as e:
            xbmcgui.Dialog().ok("AllDebrid Fehler", f"Verbindung fehlgeschlagen: {e}")
        return False

    def disconnect(self):
        self.addon.setSetting("alldebrid_token", "")
        self.addon.setSetting("alldebrid_username", "")
        xbmcgui.Dialog().ok("AllDebrid", "Konto erfolgreich getrennt.")

    def get_user_cloud(self):
        res = self._request('get', 'v4.1/magnet/status')
        if res:
            return res.get('magnets', [])
        return []

    def get_torrent_info(self, torrent_id):
        res = self._request('get', f'v4.1/magnet/status?id={torrent_id}')
        if res and 'magnets' in res:
            return res['magnets']
        return None

    def unrestrict_link(self, link):
        res = self._request('get', f'v4/link/unlock?link={link}')
        if res and 'link' in res:
            return res['link']
        return None

    @staticmethod
    def flatten_magnet_files(files_list):
        def flatten(items):
            for i in items:
                if not isinstance(i, dict): continue
                if 'e' in i: flatten(i['e'])
                else: files_append(i)
        files = []
        files_append = files.append
        flatten(files_list)
        return files


class EasyDebridClient:
    def __init__(self, addon):
        self.addon = addon
        self.token = addon.getSetting("easydebrid_token")
        self.session = requests.Session()

    def authorize(self):
        api_key = xbmcgui.Dialog().input("Geben Sie Ihren EasyDebrid API-Key ein:")
        if not api_key:
            return False
            
        headers = {'Authorization': f"Bearer {api_key}"}
        try:
            r = requests.get("https://easydebrid.com/api/v1/user/details", headers=headers, timeout=15)
            r.raise_for_status()
            res = r.json()
            username = res['id']

            self.addon.setSetting("easydebrid_token", api_key)
            self.addon.setSetting("easydebrid_username", str(username))
            xbmcgui.Dialog().ok("EasyDebrid", f"Erfolgreich autorisiert! ID: {username}")
            return True
        except Exception as e:
            xbmcgui.Dialog().ok("EasyDebrid Fehler", f"Verbindung fehlgeschlagen: {e}")
        return False

    def disconnect(self):
        self.addon.setSetting("easydebrid_token", "")
        self.addon.setSetting("easydebrid_username", "")
        xbmcgui.Dialog().ok("EasyDebrid", "Konto getrennt.")


class OffcloudClient:
    def __init__(self, addon):
        self.addon = addon
        self.token = addon.getSetting("offcloud_token")
        self.session = requests.Session()

    def _request(self, method, url, params=None, data=None):
        if not self.token:
            return None
        
        full_url = f"https://offcloud.com/api/{url}"
        if not params:
            params = {}
        params['key'] = self.token
        try:
            r = self.session.request(method, full_url, params=params, json=data, timeout=15)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            xbmc.log(f"[megastreamer] Offcloud API Error: {e}", xbmc.LOGERROR)
            return None

    def authorize(self):
        api_key = xbmcgui.Dialog().input("Geben Sie Ihren Offcloud API-Key ein:")
        if not api_key:
            return False
            
        params = {'key': api_key}
        try:
            r = requests.get("https://offcloud.com/api/account/info", params=params, timeout=15)
            r.raise_for_status()
            res = r.json()
            user_id = res.get('user_id')
            if not user_id:
                raise ValueError("Ungültiger Key.")

            self.addon.setSetting("offcloud_token", api_key)
            self.addon.setSetting("offcloud_username", str(user_id))
            xbmcgui.Dialog().ok("Offcloud", f"Erfolgreich autorisiert! User ID: {user_id}")
            return True
        except Exception as e:
            xbmcgui.Dialog().ok("Offcloud Fehler", f"Verbindung fehlgeschlagen: {e}")
        return False

    def disconnect(self):
        self.addon.setSetting("offcloud_token", "")
        self.addon.setSetting("offcloud_username", "")
        xbmcgui.Dialog().ok("Offcloud", "Konto getrennt.")

    def get_user_cloud(self):
        return self._request('get', 'cloud/history') or []

    def get_torrent_info(self, request_id):
        return self._request('get', f'cloud/explore/{request_id}?format=detailed')
