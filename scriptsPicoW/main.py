import machine
import network
import time
import ntptime
import socket
import urequests
import ujson
import dht
import config

RELAY_PIN = 15
RELAIS_CHAUFFAGE_PIN = 14
LIGHT_SENSOR_PIN = 26
DHT_PIN = 11

# Horaires modifiables dynamiquement via Supabase (format "HH:MM", entier ou décimal)
HEURE_LEVER = "08:00"
HEURE_COUCHER = "20:00"
SEUIL_LUMINOSITE_PCT = 40
OFFSET_HEURES = 2
INTERVALLE_VERIFICATION = 5
INTERVALLE_MAJ_PARAMETRES = 60  # Vérifie les nouveaux horaires sur Supabase toutes les 60s

CHAUFFAGE_ACTIF = True
CHAUFFAGE_ON = 1
CHAUFFAGE_OFF = 0
TEMP_IDEALE = 31.5
TEMP_MIN = 27.0
TEMP_MAX = 36.0

relais = machine.Pin(RELAY_PIN, machine.Pin.OUT)
relais_chauffage = machine.Pin(RELAIS_CHAUFFAGE_PIN, machine.Pin.OUT)
relais_chauffage.value(CHAUFFAGE_OFF)
capteur_lumiere = machine.ADC(LIGHT_SENSOR_PIN)
capteur_dht = dht.DHT11(machine.Pin(DHT_PIN))

mode_auto = True
prise_tapo_allumee = None


def normaliser_hhmm(valeur, defaut_hhmm):
    try:
        if valeur is None:
            return defaut_hhmm
        if isinstance(valeur, (int, float)):
            total_min = int(round(float(valeur) * 60)) % 1440
            return "{:02d}:{:02d}".format(total_min // 60, total_min % 60)

        texte = str(valeur).strip()
        if ":" in texte:
            parties = texte.split(":")
            h = int(parties[0])
            m = int(parties[1]) if len(parties) > 1 else 0
            if 0 <= h <= 23 and 0 <= m <= 59:
                return "{:02d}:{:02d}".format(h, m)
        else:
            total_min = int(round(float(texte) * 60)) % 1440
            return "{:02d}:{:02d}".format(total_min // 60, total_min % 60)
    except Exception:
        pass
    return defaut_hhmm


def hhmm_en_minutes(hhmm, defaut_minutes):
    normalise = normaliser_hhmm(hhmm, None)
    if normalise is None:
        return defaut_minutes
    h, m = normalise.split(":")
    return int(h) * 60 + int(m)


def est_dans_cycle_jour(heure, minute, lever_hhmm, coucher_hhmm):
    actuel = heure * 60 + minute
    lever = hhmm_en_minutes(lever_hhmm, 8 * 60)
    coucher = hhmm_en_minutes(coucher_hhmm, 20 * 60)

    if lever == coucher:
        return False
    if lever < coucher:
        return lever <= actuel < coucher
    # Cas où la plage jour traverse minuit (ex. 22:00 -> 06:00)
    return actuel >= lever or actuel < coucher


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(False)
    time.sleep(1)
    wlan.active(True)

    print("Réseaux visibles :")
    try:
        for r in wlan.scan():
            print("  -", r[0].decode(), "| signal:", r[3])
    except Exception as e:
        print("Scan impossible :", e)

    print("Connexion à :", config.PARTAGE_WIFI_ID)
    while not wlan.isconnected():
        wlan.disconnect()
        wlan.connect(config.PARTAGE_WIFI_ID, config.PARTAGE_WIFI_PASSWORD)
        for _ in range(15):
            statut = wlan.status()
            if wlan.isconnected():
                break
            if statut == network.STAT_WRONG_PASSWORD:
                print("Mot de passe refusé par le partage.")
                break
            if statut == network.STAT_NO_AP_FOUND:
                print("Réseau introuvable (nom incorrect, hors de portée ou en 5 GHz).")
                break
            time.sleep(1)
        if not wlan.isconnected():
            print("Échec (statut {}), nouvelle tentative...".format(wlan.status()))
            time.sleep(3)

    ip = wlan.ifconfig()[0]
    print(f"Connecté ! L'IP du Pico W est : {ip}")
    return ip


def sync_time():
    try:
        ntptime.host = "1.be.pool.ntp.org"
        ntptime.settime()
        print("Heure synchronisée avec succès.")
    except Exception as e:
        print("NTP bloqué. Forçage de la date...")
        machine.RTC().datetime((2026, 11, 2, 0, 12, 0, 0, 0))


def get_heure_locale():
    t = time.localtime(time.time() + (OFFSET_HEURES * 3600))
    return t[3], t[4]


def recuperer_parametres_db():
    global HEURE_LEVER, HEURE_COUCHER
    try:
        headers = {
            "apikey": config.API_KEY,
            "Authorization": f"Bearer {config.API_KEY}"
        }
        # Interroge la table Supabase "Parametres" filtrée par l'ID utilisateur
        url = f"{config.API_URL}/rest/v1/Parametres?id_Ut=eq.{config.ID_UT}&select=heure_lever,heure_coucher"
        res = urequests.get(url, headers=headers)

        if res.status_code == 200:
            data = res.json()
            if len(data) > 0:
                HEURE_LEVER = normaliser_hhmm(data[0].get('heure_lever'), HEURE_LEVER)
                HEURE_COUCHER = normaliser_hhmm(data[0].get('heure_coucher'), HEURE_COUCHER)
        res.close()
    except Exception as e:
        print("Erreur de récupération des paramètres :", e)


def lire_dht():
    try:
        capteur_dht.measure()
        return capteur_dht.temperature(), capteur_dht.humidity()
    except OSError:
        print("Erreur de lecture DHT11 (timeout). Vérifier le branchement de DATA.")
        return None, None

def commander_prise_tapo(allumer):
    global prise_tapo_allumee
    if prise_tapo_allumee == allumer:
        return

    url = config.TAPO_ON_URL if allumer else config.TAPO_OFF_URL
    res = None
    try:
        res = urequests.get(url)
        if res.status_code == 200:
            prise_tapo_allumee = allumer
            print("Prise Tapo :", "ALLUMÉE" if allumer else "ÉTEINTE")
        else:
            print("Erreur HTTP serveur Tapo :", res.status_code)
    except Exception as e:
        print("Erreur communication Tapo :", e)
    finally:
        if res is not None:
            res.close()
            

def envoyer_donnees_db(temp, hum, lum, alerte_msg, etat_lumiere, mode):
    try:
        payload = {
            "temperature": temp,
            "humidite": hum,
            "luminosite": lum,
            "etat_relais": etat_lumiere,
            "mode_auto": mode,
            "alerte": alerte_msg,
            "id_Ut": config.ID_UT
        }
        headers = {
            "Content-Type": "application/json",
            "apikey": config.API_KEY,
            "Authorization": f"Bearer {config.API_KEY}"
        }

        donnees_encodees = ujson.dumps(payload).encode('utf-8')

        res = urequests.post(f"{config.API_URL}/rest/v1/Donnees_Capteurs", data=donnees_encodees, headers=headers)
        print("Données envoyées à Supabase. Statut HTTP :", res.status_code)
        res.close()
    except Exception as e:
        print("Erreur d'envoi à la DB :", e)


def main():
    global mode_auto
    ip = connect_wifi()
    sync_time()

    # Récupération initiale des paramètres de cycle au démarrage
    recuperer_parametres_db()

    addr = socket.getaddrinfo('0.0.0.0', 80)[0][-1]
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(addr)
    s.listen(1)
    s.settimeout(0.5)
    print(f"Serveur prêt à recevoir des commandes sur http://{ip}")

    derniere_verif_temps = 0
    derniere_maj_parametres = time.time()

    while True:
        try:
            client, addr_client = s.accept()
            requete = client.recv(1024).decode('utf-8')

            if 'GET /api/force-on' in requete:
                mode_auto = False
                relais.value(1)
                print(">>> Action Web : Mode MANUEL -> LUMIÈRE ALLUMÉE")
            elif 'GET /api/force-off' in requete:
                mode_auto = False
                relais.value(0)
                print(">>> Action Web : Mode MANUEL -> LUMIÈRE ÉTEINTE")
            elif 'GET /api/auto' in requete:
                mode_auto = True
                derniere_verif_temps = 0
                print(">>> Action Web : Mode AUTO RÉACTIVÉ")

            reponse = "HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nContent-Type: text/plain\r\n\r\nOK"
            client.send(reponse)
            client.close()
        except OSError:
            pass

        maintenant = time.time()

        # Actualisation périodique des horaires depuis Supabase (toutes les 60s)
        if maintenant - derniere_maj_parametres >= INTERVALLE_MAJ_PARAMETRES:
            derniere_maj_parametres = maintenant
            recuperer_parametres_db()

        if maintenant - derniere_verif_temps >= INTERVALLE_VERIFICATION:
            derniere_verif_temps = maintenant
            heure, minute = get_heure_locale()

            lum_brute = capteur_lumiere.read_u16()
            lum_pourcentage = round(((65535 - lum_brute) / 65535) * 100, 1)
            est_jour = est_dans_cycle_jour(heure, minute, HEURE_LEVER, HEURE_COUCHER)

            temp, hum = lire_dht()

            if mode_auto:
                if est_jour:
                    if lum_pourcentage < SEUIL_LUMINOSITE_PCT:
                        relais.value(1)
                    else:
                        relais.value(0)
                else:
                    relais.value(0)

            alerte_actuelle = "Aucune"
            etat_chauffage = 0

            if temp is not None:
                if CHAUFFAGE_ACTIF:
                    if temp < TEMP_IDEALE:
                        relais_chauffage.value(CHAUFFAGE_ON)
                        commander_prise_tapo(True)
                        etat_chauffage = 1
                    else:
                        relais_chauffage.value(CHAUFFAGE_OFF)
                        commander_prise_tapo(False)

                if temp < TEMP_MIN:
                    alerte_actuelle = "Alerte FROID"
                elif temp > TEMP_MAX:
                    alerte_actuelle = "Alerte CHAUD"
            else:
                relais_chauffage.value(CHAUFFAGE_OFF)
                commander_prise_tapo(False)

            if alerte_actuelle == "Aucune":
                if est_jour and lum_pourcentage < SEUIL_LUMINOSITE_PCT:
                    alerte_actuelle = "Trop sombre en journee"
                elif not est_jour and lum_pourcentage > SEUIL_LUMINOSITE_PCT:
                    alerte_actuelle = "Trop lumineux la nuit"

            print(f"[{heure:02d}:{minute:02d}] (Cycle {HEURE_LEVER}-{HEURE_COUCHER}) Auto: {mode_auto} | Relais: {relais.value()} | Lum: {lum_pourcentage}% | "
                  f"Temp: {temp}°C | Hum: {hum}% | Chauffage: {'ON' if etat_chauffage else 'OFF'} | Alerte: {alerte_actuelle}")

            envoyer_donnees_db(temp, hum, lum_pourcentage, alerte_actuelle, relais.value(), mode_auto)


if __name__ == '__main__':
    main()
