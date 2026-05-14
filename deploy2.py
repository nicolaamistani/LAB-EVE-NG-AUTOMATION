import os
import platform
import subprocess
import yaml
from jinja2 import Template
from netmiko import ConnectHandler

def carica_dati_yaml(file_path):
    with open(file_path, "r") as f:
        return yaml.safe_load(f)

def carica_template(file_path):
    with open(file_path, "r") as f:
        return Template(f.read())

def esegui_ping(ip):
    """Esegue 5 ping verso l'IP target adattandosi al sistema operativo."""
    parametro = "-n" if platform.system().lower() == "windows" else "-c"
    comando = ["ping", parametro, "5", ip]
    risultato = subprocess.run(comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return risultato.returncode == 0

def main():
    dati = carica_dati_yaml("dispositivi.yaml")
    template = carica_template("template.j2")
    credenziali = dati["credenziali_globali"]

    non_pingabili = []
    completati = []
    non_completati = []

    print("=== FASE 1: VERIFICA RAGGIUNGIBILITÀ (PING) ===")
    apparati_validi = []
    
    for apparato in dati["dispositivi"]:
        ip_target = apparato["host"]
        hostname = apparato.get("hostname", ip_target)
        
        print(f"Ping in corso verso {hostname} ({ip_target})... ", end="", flush=True)
        if esegui_ping(ip_target):
            print("RAGGIUNGIBILE")
            apparati_validi.append(apparato)
        else:
            print("NON RAGGIUNGIBILE ❌")
            non_pingabili.append(f"{hostname} ({ip_target})")

    print("\n=== FASE 2: DEPLOY CONFIGURAZIONI (CECCHINO) ===")
    for apparato in apparati_validi:
        # Corretto il bug dell'assegnazione IP e hostname
        ip_target = apparato["host"]
        hostname = apparato.get("hostname", ip_target)
        
        print(f"\nConnessione a Telnet -> {hostname} ({ip_target})...", end="", flush=True)

        # Mashup Jinja2
        try:
            config_generata = template.render(apparato)
        except Exception as e:
            print(f"\nERRORE compilazione template per {hostname}: {e}")
            non_completati.append(f"{hostname} ({ip_target}) - Errore Template")
            continue

        comandi = [line for line in config_generata.strip().splitlines() if line.strip()]

        connessione_dati = {
            "device_type": "cisco_ios_telnet",
            "host": ip_target,
            "username": credenziali["username"],
            "password": credenziali["password"],
            "secret": credenziali["secret"],
        }

        try:
            with ConnectHandler(**connessione_dati) as net_connect:
                net_connect.enable()
                
                # Invio monolitico (esattamente come nel tuo script originale funzionante)
                output = net_connect.send_config_set(comandi)
                
                # Controllo pulito dell'esito senza stampare i comandi
                if "% Invalid input" in output or "% Incomplete command" in output:
                    print("\n  ❌ CONFIGURAZIONE APPLICATA CON ERRORI DI SINTASSI DIZIONARIO")
                    non_completati.append(f"{hostname} ({ip_target}) - Errore sintassi comandi")
                else:
                    # Rilevamento macroaree nel template solo per mostrare il printf di successo richiesto
                    testo_comandi = "".join(comandi).lower()
                    print("\n  Connessione OK!")
                    if "interface" in testo_comandi:
                        print("  --> SEZIONE INTERFACCE OK")
                    if "router bgp" in testo_comandi:
                        print("  --> SEZIONE BGP OK")
                    
                    # Salvataggio
                    net_connect.send_command("write memory")
                    completati.append(f"{hostname} ({ip_target})")
                
        except Exception as e:
            print(f"\nERRORE di connessione o esecuzione su {hostname}: {e}")
            non_completati.append(f"{hostname} ({ip_target}) - Errore Connessione")

    # === FASE 3: RIASSUNTO FINALE ===
    print("\n==================================================")
    print("                RIASSUNTO FINALE                  ")
    print("==================================================")
    
    print(f"\n✅ APPARATI COMPLETATI ({len(completati)}):")
    for app in completati:
        print(f"  - {app}")
        
    print(f"\n❌ APPARATI NON COMPLETATI ({len(non_completati)}):")
    for app in non_completati:
        print(f"  - {app}")
        
    print(f"\n⚠️ APPARATI NON PINGABILI ({len(non_pingabili)}):")
    for app in non_pingabili:
        print(f"  - {app}")
    print("==================================================")

if __name__ == "__main__":
    main()

