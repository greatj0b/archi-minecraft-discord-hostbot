# archi-minecraft-discord-hostbot

install/usage steps:

install docker (with docker compose)

pip install -r requirements.txt

copy init-db.py.example to init-db.py and modify to match the tunnels you set up on playit.gg

docker run --name playit-agent --rm -d --net=host -e SECRET_KEY=GetThisFromThePlayitWebsite ghcr.io/playit-cloud/playit-agent:0.16

copy .env.example to .env and modify with your key & admin role name. admin role name will NOT be the role ID, it will be the human-friendly name (eg. "Archipelago Admin")

python3 ./bot.py

(can be daemonized with systemd)

available commands:

(/apmc_host apmc_file) - starts everything

(/apmc_end instance_name) - kills/removes an existing session. this will delete all files associated with that session