import os
import time
import sqlite3
import threading
import xbmc
import xbmcgui
import xbmcvfs

class Bookmarks:
    def __init__(self, profile_path):
        self.db_path = os.path.join(profile_path, 'bookmarks.db')
        self._init_db()

    def _init_db(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS bookmark (
                    name TEXT UNIQUE,
                    time_in_seconds REAL,
                    total_time REAL,
                    timestamp REAL
                )
            ''')
            conn.commit()
            conn.close()
        except Exception as e:
            xbmc.log(f"[megastreamer] Bookmarks DB init error: {e}", xbmc.LOGERROR)

    def get_bookmark(self, name):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('SELECT time_in_seconds, total_time FROM bookmark WHERE name = ?', (name,))
            row = cursor.fetchone()
            conn.close()
            if row:
                return row[0], row[1]
        except Exception as e:
            xbmc.log(f"[megastreamer] Bookmarks DB get error: {e}", xbmc.LOGERROR)
        return None

    def save_bookmark(self, name, time_in_seconds, total_time):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO bookmark (name, time_in_seconds, total_time, timestamp)
                VALUES (?, ?, ?, ?)
            ''', (name, time_in_seconds, total_time, time.time()))
            conn.commit()
            conn.close()
        except Exception as e:
            xbmc.log(f"[megastreamer] Bookmarks DB save error: {e}", xbmc.LOGERROR)

    def delete_bookmark(self, name):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM bookmark WHERE name = ?', (name,))
            conn.commit()
            conn.close()
        except Exception as e:
            xbmc.log(f"[megastreamer] Bookmarks DB delete error: {e}", xbmc.LOGERROR)


class MegaStreamerPlayer(xbmc.Player):
    def __init__(self, addon, bookmarks):
        super().__init__()
        self.addon = addon
        self.bookmarks = bookmarks
        self.playing_name = None
        self.is_active = False
        self.monitor_thread = None

    def onAVStarted(self):
        try:
            playing_file = self.getPlayingFile()
            self.playing_name = self.getVideoInfoTag().getTitle() or xbmc.getInfoLabel('Player.Title') or os.path.basename(playing_file)
            
            window = xbmcgui.Window(10000)
            pending_name = window.getProperty("megastreamer.resume_name")
            pending_offset = window.getProperty("megastreamer.resume_offset")
            
            if pending_name and pending_name == self.playing_name and pending_offset:
                try:
                    offset = float(pending_offset)
                    if offset > 0:
                        xbmc.log(f"[megastreamer] Seeking to saved resume position: {offset}s", xbmc.LOGINFO)
                        self.seekTime(offset)
                except ValueError:
                    pass
                window.clearProperty("megastreamer.resume_name")
                window.clearProperty("megastreamer.resume_offset")
                
            self.is_active = True
            self.monitor_thread = threading.Thread(target=self._monitor_playback, daemon=True)
            self.monitor_thread.start()
        except Exception as e:
            xbmc.log(f"[megastreamer] Player onAVStarted error: {e}", xbmc.LOGERROR)

    def onPlayBackStopped(self):
        self._playback_finished()

    def onPlayBackEnded(self):
        self._playback_finished()

    def onPlayBackError(self):
        self._playback_finished()

    def _playback_finished(self):
        self.is_active = False
        self.playing_name = None

    def _monitor_playback(self):
        xbmc.log("[megastreamer] Player monitoring thread started.", xbmc.LOGINFO)
        while self.is_active and not xbmc.Monitor().abortRequested():
            try:
                # Confirm bookmarks are enabled in settings
                enabled = True
                try:
                    enabled = self.addon.getSettingBool("bookmarks")
                except Exception:
                    try:
                        enabled = self.addon.getSetting("bookmarks").lower() == "true"
                    except Exception:
                        pass
                
                if not enabled:
                    break
                    
                if self.isPlayingVideo():
                    curr_time = self.getTime()
                    total_time = self.getTotalTime()
                    
                    if total_time > 0:
                        percent = (curr_time / total_time) * 100
                        # Save bookmark past 3 mins and under 85% progress
                        if curr_time > 180 and percent < 85:
                            self.bookmarks.save_bookmark(self.playing_name, curr_time, total_time)
                        elif percent >= 85:
                            self.bookmarks.delete_bookmark(self.playing_name)
                else:
                    break
            except Exception:
                pass
            time.sleep(5)
        xbmc.log("[megastreamer] Player monitoring thread stopped.", xbmc.LOGINFO)
