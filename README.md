# inframap-agent

Agent léger écrit en Python pour la plateforme **[InfraMap](https://inframap.io)**. Il tourne sur une machine (serveur, VM) et envoie périodiquement son état à l'API InfraMap sous forme de « heartbeat ».

## Ce que l'agent remonte

- **Identité :** nom de la machine (hostname), FQDN, adresse IP principale
- **Système :** OS, distribution et version, noyau, architecture, type de virtualisation (KVM, VMware, VirtualBox, etc.)
- **Métriques :** CPU (nombre et modèle), charge moyenne, RAM, swap, disque, durée de fonctionnement, nombre de processus
- **Réseau :** interfaces principales (nom, IPv4, IPv6, MAC, état)

Les données sont envoyées en JSON par `POST` sur `/api/v1/agent/heartbeat`.

## Prérequis

- Python 3
- [`requests`](https://pypi.org/project/requests/) (obligatoire)
- [`psutil`](https://pypi.org/project/psutil/) (recommandé : sans lui, seules les informations de base sont envoyées)

```bash
pip install requests psutil
# ou, sur Debian/Ubuntu : sudo apt install -y python3-psutil python3-requests
```

## Utilisation

```bash
export INFRAMAP_AGENT_TOKEN="votre-jeton-agent"
export INFRAMAP_API_URL="https://votre-api"   # optionnel
export INFRAMAP_INTERVAL=60                   # optionnel, en secondes
python3 inframap_agent.py
```

| Variable | Obligatoire | Valeur par défaut | Rôle |
|---|---|---|---|
| `INFRAMAP_AGENT_TOKEN` | oui | aucune | Jeton qui identifie l'agent auprès de l'API |
| `INFRAMAP_API_URL` | non | `http://127.0.0.1:8000` | Adresse du backend InfraMap |
| `INFRAMAP_INTERVAL` | non | `60` | Délai entre deux envois, en secondes |

Si le jeton n'est pas défini, l'agent s'arrête avec un message d'erreur.

## Sécurité

- Le jeton se passe par **variable d'environnement** : il n'est jamais écrit dans le code ni dans le dépôt. Ne le publiez pas.
- Le jeton est envoyé dans le corps de la requête. En dehors d'un test local, utilisez une URL **HTTPS** pour `INFRAMAP_API_URL`, sinon il circule en clair.

## Limites

- L'agent envoie un état à intervalle fixe. Il n'exécute aucune commande reçue du serveur.
- Les valeurs par défaut conviennent pour un test local. Une installation durable demande un service systemd (non fourni ici).
