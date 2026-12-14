import asyncio
from flask import Flask
from tapo import ApiClient

app = Flask(__name__)

EMAIL_TAPO = "votre_email@exemple.com"
MDP_TAPO = "votre_mot_de_passe_tapo"
IpPrise = 'iprise'


async def piloter_prise(allumer: bool):
    client = ApiClient(EMAIL_TAPO, MDP_TAPO)
    prise = await client.p110(IpPrise)
    if allumer:
        await prise.on()
    else:
        await prise.off()


@app.route("/chauffage/on", methods=["GET"])
def chauffage_on():
    try:
        asyncio.run(piloter_prise(True))
        print("Prise Tapo : ALLUMÉE")
        return "ON", 200
    except Exception as e:
        print("Erreur Tapo (ON) :", e)
        return str(e), 500


@app.route("/chauffage/off", methods=["GET"])
def chauffage_off():
    try:
        asyncio.run(piloter_prise(False))
        print("Prise Tapo : ÉTEINTE")
        return "OFF", 200
    except Exception as e:
        print("Erreur Tapo (OFF) :", e)
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
