import discord
from discord import app_commands
import aiohttp # Used for asynchronously fetching the file content
import os
from dotenv import load_dotenv
import subprocess
import sqlite3

load_dotenv()

# Define the directory where files will be saved
SAVE_DIR = "apmc"
if not os.path.exists(SAVE_DIR):
    os.makedirs(SAVE_DIR)

# Set discord role name from environment variable
ARCHI_ADMIN_ROLE = os.getenv("archi_admin_role")

# Bot setup with intents
intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

@client.event
async def on_ready():
    await tree.sync()
    print(f'Logged in as {client.user}')

@tree.command(
    name="apmc_host",
    description="Hosts a Minecraft Archipelago server from an APMC file and returns the hostname/port for connection.",
)
@app_commands.describe(
    apmc_file="The APMC file you want to upload"
)
async def save_file_command(interaction: discord.Interaction, apmc_file: discord.Attachment):
    # Ensure the attachment is a file, not just a link
    if not apmc_file.filename or not apmc_file.filename.endswith('.apmc'):
        await interaction.response.send_message("Invalid attachment provided. Please provide a `.apmc` file.", ephemeral=True)
        return
    if ARCHI_ADMIN_ROLE not in [role.name for role in interaction.user.roles]:
        await interaction.response.send_message("You do not have permission to use this command!", ephemeral=True)
        return
    # Define the local path to save the file
    apmc_file_path = os.path.join(SAVE_DIR, apmc_file.filename)
    try:
        # Use aiohttp to fetch the file content asynchronously
        async with aiohttp.ClientSession() as session:
            async with session.get(apmc_file.url) as resp:
                if resp.status == 200:
                    # Read the content and write it to a local file
                    with open(apmc_file_path, 'wb') as f:
                        f.write(await resp.read())
                    #await interaction.response.send_message(f"File **{apmc_file.filename}** saved successfully to `{SAVE_DIR}`!")
                    await interaction.response.send_message(f"File `{apmc_file.filename}` uploaded successfully!")
                    original_message = await interaction.original_response()

                    # Create sqlite database connection
                    conn = sqlite3.connect('server-instances.db')
                    cursor = conn.cursor()

                    # Find a free server instance
                    cursor.execute("SELECT * FROM instances WHERE status = 'FREE' LIMIT 1")
                    free_instance_row = cursor.fetchone()
                    if not free_instance_row:
                        await original_message.edit(content="No free server instances are currently available. Please try again later.")
                        subprocess.run(["rm", apmc_file_path])
                        return
                    free_instance = {
                        'id': free_instance_row[0], 
                        'dns': free_instance_row[1],
                        'instance_name': free_instance_row[2],
                        'port': free_instance_row[3],
                        'status': free_instance_row[4]
                    }
                    server_name = free_instance.get('instance_name')
                    new_content = original_message.content + f"\n**Server Instance Name:** `{server_name}`"
                    await original_message.edit(content=new_content)
                    # Set up file structure and copy template files
                    folder_name = os.path.join("servers", server_name)
                    os.mkdir(folder_name)
                    subprocess.run(["cp", "templates/docker-compose.yml.tmp", os.path.join(folder_name, "docker-compose.yml")])
                    subprocess.run(["cp", "templates/mods.txt", os.path.join(folder_name, "mods.txt")])
                    subprocess.run(["mv", apmc_file_path, os.path.join(folder_name, apmc_file.filename)])
                    new_content = new_content + f"\nServer files set up in `./{folder_name}`"
                    await original_message.edit(content=new_content)
                    # Grab port from free instance
                    port = free_instance.get('port')
                    # Create a .env file for docker-compose
                    env_file_path = os.path.join(folder_name, ".app_env")
                    with open(env_file_path, 'w') as env_file:
                        env_file.write(f"MC_CONTAINER_NAME={server_name}\n")
                        env_file.write(f"MC_PORT={port}\n")
                        env_file.write(f"APMC_FILE_NAME={apmc_file.filename}\n")
                    # Start the Docker container using docker-compose
                    new_content = new_content + f"\nStarting container `{server_name}`"
                    await original_message.edit(content=new_content)
                    subprocess.run(["docker", "compose", "--env-file", f"{env_file_path}", "-f", os.path.join(folder_name, "docker-compose.yml"), "up", "-d"], check=True)
                    # Final message with connection details
                    new_content = new_content + f"\n**Minecraft Archipelago Server `{server_name}` is starting!**\n\nYou can connect your Minecraft client using the following address:\n`{free_instance.get('dns')}:25565`\n\n*Please allow a few minutes for the server to fully start up.*\n\nTerminate the server by using `/apmc_end {server_name}` when session is done. **Server will be deleted**"
                    await original_message.edit(content=new_content)
                    # Mark the instance as IN_USE
                    cursor.execute("UPDATE instances SET status = 'IN_USE' WHERE id = ?", (free_instance['id'],))
                    conn.commit()
                    conn.close()
                else:
                    await interaction.response.send_message("Failed to download the file from Discord's servers.", ephemeral=True)
                    return
    except Exception as e:
        await interaction.response.send_message(f"An error occurred while saving the file: `{e}`", ephemeral=True)
        return

@tree.command(
    name="apmc_end",
    description="Ends (removes) a running Minecraft Archipelago server given its instance name.",
)
@app_commands.describe(
    instance_name="The instance name of the server to end"
)
async def end_apmc_command(interaction: discord.Interaction, instance_name: str):
    # Check if instance exists as a docker container
    if ARCHI_ADMIN_ROLE not in [role.name for role in interaction.user.roles]:
        await interaction.response.send_message("You do not have permission to use this command!", ephemeral=True)
        return
    try:
        # Stop and remove the Docker container using docker-compose
        folder_name = os.path.join("servers", instance_name)
        if not os.path.exists(folder_name):
            await interaction.response.send_message(f"No server instance named `{instance_name}` found.", ephemeral=True)
            return
        await interaction.response.send_message(f"Server instance `{instance_name}` is being stopped and removed.")
        env_file_path = os.path.join(folder_name, ".app_env")
        subprocess.run(["docker", "compose", "--env-file", f"{env_file_path}", "-f", os.path.join(folder_name, "docker-compose.yml"), "down"], check=True)
        # Optionally, remove the server files
        subprocess.run(["rm", "-rf", folder_name])
        # Create sqlite database connection
        conn = sqlite3.connect('server-instances.db')
        cursor = conn.cursor()
        # Mark the instance as FREE
        cursor.execute("UPDATE instances SET status = 'FREE' WHERE shortname = ?", (instance_name,))
        conn.commit()
        conn.close()
    except Exception as e:
        await interaction.response.send_message(f"An error occurred while ending the server instance: `{e}`", ephemeral=True)
        return

# Run the bot
token = os.getenv("bot_token")
client.run(token)
