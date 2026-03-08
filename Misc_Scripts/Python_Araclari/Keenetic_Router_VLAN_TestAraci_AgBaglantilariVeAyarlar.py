import requests
import time
import sys
import json

# === MODEM AYARLARI (kendi bilgilerini gir) ===
keenetic_ip = "http://192.168.1.1"
username = "admin"
password = "Keeceo25!"

# === Test aralığı ===
vlan_start = 2
vlan_end = 500

# === Keenetic API URL'leri ===
session = requests.Session()
login_url = f"{keenetic_ip}/auth"  # Ana giriş URL'si
rci_url = f"{keenetic_ip}/rci"     # RCI API URL'si
vlan_url = f"{rci_url}/wan/eth0/settings"
pppoe_status_url = f"{rci_url}/wan/pppoe0/status"
pppoe_info_url = f"{rci_url}/wan/pppoe0/info"

# === Giriş fonksiyonu ===
def keenetic_login():
    try:
        # Önce ana sayfaya istek at
        r = session.get(keenetic_ip, timeout=10)
        
        # Giriş isteği için yeni format
        login_data = {
            "username": username,
            "password": password,
            "showpw": 0
        }
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": keenetic_ip,
            "Referer": f"{keenetic_ip}/"
        }
        
        # Giriş isteği
        r = session.post(login_url, data=login_data, headers=headers, timeout=10)
        
        if r.status_code == 200:
            # RCI API'sine erişim kontrolü
            test_rci = session.get(f"{rci_url}/system/name", headers=headers, timeout=5)
            if test_rci.status_code == 200:
                return True
            print("RCI API'ye erişilemedi")
            return False
            
        print(f"Giriş hatası: HTTP {r.status_code}")
        print(f"Hata detayı: {r.text}")
        return False
    except requests.exceptions.Timeout:
        print("Giriş zaman aşımına uğradı")
        return False
    except requests.exceptions.ConnectionError:
        print("Bağlantı hatası: Modem erişilebilir mi?")
        return False
    except Exception as e:
        print(f"Beklenmeyen hata: {str(e)}")
        return False

# === VLAN ID uygula ===
def set_vlan(vlan_id):
    try:
        headers = {
            "Content-Type": "application/json",
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": keenetic_ip,
            "Referer": f"{keenetic_ip}/"
        }
        data = {
            "vlan-id": vlan_id
        }
        r = session.post(vlan_url, json=data, headers=headers, timeout=10)
        if r.status_code == 200:
            return True
        print(f"VLAN ayarlama hatası: HTTP {r.status_code}")
        print(f"Hata detayı: {r.text}")
        return False
    except requests.exceptions.Timeout:
        print("VLAN ayarlama zaman aşımına uğradı")
        return False
    except requests.exceptions.ConnectionError:
        print("VLAN ayarlama bağlantı hatası")
        return False
    except Exception as e:
        print(f"VLAN ayarlama hatası: {str(e)}")
        return False

# === PPPoE bağlantı durumu kontrolü ===
def get_pppoe_status():
    try:
        headers = {
            "Content-Type": "application/json",
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": keenetic_ip,
            "Referer": f"{keenetic_ip}/"
        }
        r = session.get(pppoe_status_url, headers=headers, timeout=10)
        if r.status_code == 200:
            return r.json().get("state", "unknown")
        print(f"PPPoE durum kontrolü hatası: HTTP {r.status_code}")
        print(f"Hata detayı: {r.text}")
        return "error"
    except requests.exceptions.Timeout:
        return "timeout"
    except requests.exceptions.ConnectionError:
        return "connection_error"
    except Exception as e:
        print(f"PPPoE durum kontrolü hatası: {str(e)}")
        return "error"

# === PPPoE IP bilgisi kontrolü ===
def get_pppoe_info():
    try:
        headers = {
            "Content-Type": "application/json",
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": keenetic_ip,
            "Referer": f"{keenetic_ip}/"
        }
        r = session.get(pppoe_info_url, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            return {
                "ip": data.get("ip", "Bilinmiyor"),
                "dns1": data.get("dns1", "Bilinmiyor"),
                "dns2": data.get("dns2", "Bilinmiyor"),
                "gateway": data.get("gateway", "Bilinmiyor")
            }
        print(f"IP bilgisi alınamadı: HTTP {r.status_code}")
        print(f"Hata detayı: {r.text}")
        return None
    except Exception as e:
        print(f"IP bilgisi alınamadı: {str(e)}")
        return None

# === ANA ÇALIŞMA ===
def main():
    print(f"Keenetic'e bağlanılıyor: {keenetic_ip} ...")
    if not keenetic_login():
        print("❌ Giriş başarısız. Lütfen ayarları kontrol edin.")
        return

    print(f"✅ Giriş başarılı. VLAN {vlan_start}–{vlan_end} arası test ediliyor...\n")

    for vlan in range(vlan_start, vlan_end + 1):
        print(f"🔄 VLAN {vlan} deneniyor...", end=" ")
        if not set_vlan(vlan):
            print("⛔ VLAN ayarlanamadı.")
            continue
        
        # PPPoE bağlantısının kurulması için bekleme
        print("Bağlantı bekleniyor...", end=" ")
        time.sleep(8)
        
        status = get_pppoe_status()
        if status == "connected":
            print(f"✅ BAĞLANDI!")
            # IP bilgilerini al
            info = get_pppoe_info()
            if info:
                print("\n=== BAĞLANTI BİLGİLERİ ===")
                print(f"VLAN ID: {vlan}")
                print(f"IP Adresi: {info['ip']}")
                print(f"Gateway: {info['gateway']}")
                print(f"DNS 1: {info['dns1']}")
                print(f"DNS 2: {info['dns2']}")
                print("========================\n")
            else:
                print(f"✅ BAĞLANDI! → VLAN {vlan} (IP bilgisi alınamadı)")
            
            print("\nBaşarılı VLAN ID bulundu! Program sonlandırılıyor...")
            sys.exit(0)
        else:
            print(f"❌ {status}")
        
        time.sleep(2)

if __name__ == "__main__":
    main()
