import discord
from discord import app_commands
from database_handler import db
import os
import io
from lobby_handler import lobby_handler

REDIRECT_URL = os.environ ["REDIRECT_URL"]
DEV_GUILD_ID = os.environ.get("DEV_GUILD_ID")

class DiscordBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(intents=intents)

        self.tree = app_commands.CommandTree(self)
        self.spectate_channel = None
        self.lobby_channel = None

    async def setup_hook(self):
        if DEV_GUILD_ID:
            guild = discord.Object(id=DEV_GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            commands = await self.tree.sync(guild=guild)
            print(f"Synced commands to dev guild {DEV_GUILD_ID}:")
        else:
            commands = await self.tree.sync()
            print("Synced commands globally:")

        for command in commands:
            print(f"  /{command.name}")

    async def on_ready(self):
        print(f"Logged in as {self.user}")

        await self.cleanup_stale_guilds()

    async def cleanup_stale_guilds(self):
        actual_guild_ids = {guild.id for guild in self.guilds}
        database_guild_ids = db.get_all_guild_ids()

        stale_guild_ids = database_guild_ids - actual_guild_ids

        for guild_id in stale_guild_ids:
            print(f"Removing stale guild {guild_id} from database")
            db.delete_guild(guild_id)

    async def on_guild_remove(self, guild):
        print(f"Bot removed from guild {guild.id} ({guild.name})")
        db.delete_guild(guild.id)

    def make_match_started_view(self, match_id):
        view = discord.ui.View()

        view.add_item(
            discord.ui.Button(
                label="Spectate",
                url=f"{REDIRECT_URL}/spectate/{match_id}",
            )
        )

        view.add_item(
            discord.ui.Button(
                label="AoE2 Companion",
                url=f"https://www.aoe2companion.com/matches/{match_id}",
            )
        )

        view.add_item(
            discord.ui.Button(
                label="AoE2 Insights",
                url=f"https://www.aoe2insights.com/match/{match_id}",
            )
        )

        return view

    def make_match_finished_view(self, match_id):
        view = discord.ui.View()

        view.add_item(
            discord.ui.Button(
                label="AoE2 Companion",
                url=f"https://www.aoe2companion.com/matches/{match_id}",
            )
        )

        view.add_item(
            discord.ui.Button(
                label="AoE2 Insights",
                url=f"https://www.aoe2insights.com/match/{match_id}",
            )
        )

        return view

    async def send_match_message(self, content, image, match_id, guild_id):
        print(f"send_match_message called for match {match_id}, guild {guild_id}")

        settings = db.get_channel_ids(guild_id)
        if settings is None:
            print(f"  no channel settings for guild {guild_id}")
            return None

        channel_id = settings["spectate_channel_id"]
        if channel_id is None:
            print(f"  spectate_channel_id not set for guild {guild_id}")
            return None

        channel = self.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(channel_id)

            except discord.Forbidden:
                print(f"  No permission to access channel {channel_id} in guild {guild_id}")
                return None
            except discord.HTTPException as e:
                print(f"  Failed to fetch channel having id {channel_id} with error message: {e}")
                return None
        print(f"  resolved channel: {channel}")

        filename = f"match_{match_id}.png"

        try:
            if image is not None:
                file = discord.File(
                    io.BytesIO(image.getvalue()),
                    filename=filename,
                )

                message = await channel.send(
                    content=content,
                    file=file,
                    view=self.make_match_started_view(match_id),
                )
            else:
                message = await channel.send(
                    content=content,
                    view=self.make_match_started_view(match_id),
                )
            print(f"  sent message {message.id}")
        except discord.HTTPException as e:
            print(f"  Failed to send match message: {e}")
            return None

        return message.id

    async def update_match_message(self, message_id, guild_id, content, image, match_id):
        print(f"update_match_message called for match {match_id}, guild {guild_id}")

        settings = db.get_channel_ids(guild_id)
        if settings is None:
            print(f"  no channel settings for guild {guild_id}")
            return None

        channel_id = settings["spectate_channel_id"]
        if channel_id is None:
            print(f"  spectate_channel_id not set for guild {guild_id}")
            return None

        channel = self.get_channel(channel_id)
        if channel is None:
            channel = await self.fetch_channel(channel_id)
        print(f"  resolved channel: {channel}")

        message = await channel.fetch_message(message_id)

        filename = f"match_{match_id}.png"
        file = discord.File(
            io.BytesIO(image.getvalue()),
            filename=filename,
        )
        try:
            message = await message.edit(
                content=content,
                attachments=[file],
                view=self.make_match_finished_view(match_id),
            )
            print(f"  sent updated {message.id}")
        except discord.HTTPException as e:
            print(f"  Failed to update match message: {e}")
            return False

        return True

    async def delete_match_message(self, message_id, guild_id, match_id):
        print(f"delete_match_message called for match {match_id}, guild {guild_id}")

        settings = db.get_channel_ids(guild_id)
        if settings is None:
            print(f"  no channel settings for guild {guild_id}")
            return None

        channel_id = settings["spectate_channel_id"]
        if channel_id is None:
            print(f"  spectate_channel_id not set for guild {guild_id}")
            return None

        channel = self.get_channel(channel_id)
        if channel is None:
            channel = await self.fetch_channel(channel_id)
        print(f"  resolved channel: {channel}")

        try:
            message = await channel.fetch_message(message_id)
            await message.delete()
            print(f"  message deleted: {message_id}")

        except discord.NotFound:
            print(f"  message {message_id} was not found")
            return False

        except discord.HTTPException as e:
            print(f"  failed to delete match message: {e}")
            return False

        return True


    
bot = DiscordBot()

@bot.tree.command(
    name="register",
    description="Register your AoE2 profile"
)

@app_commands.describe(profile_id="Your AoE2 Companion profile ID")
async def register(
        interaction: discord.Interaction,
        profile_id: int,
):
    success = db.add_member(
        interaction.guild_id,
        interaction.user.id,
        profile_id
    )

    if success:
        await interaction.response.send_message(
            f"Registered AoE2 profile `{profile_id}`.",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            "You are already registered, or that AoE2 profile is already registered.",
            ephemeral=True
        )

@bot.tree.command(
    name="members",
    description="Show registered AoE2 accounts"
)
@app_commands.checks.has_role('PK99 AoE2 Bot')
async def members(interaction: discord.Interaction):
    await interaction.response.defer()

    members = db.read_all_members_by_guild (interaction.guild.id)

    if not members:
        await interaction.followup.send(
            "No members are registered.",
            ephemeral=True
        )
        return

    lines = ["**Registered AoE2 accounts:**"]

    for discord_id, profile_ids in members.items():
        try:
            user = await interaction.guild.fetch_member(discord_id)
            name = user.mention
        except discord.NotFound:
            name = f"`{discord_id}`"

        lines.append(f"\n{name}")

        for profile_id in profile_ids:
            lines.append(f"  └─ `{profile_id}`")

    await interaction.followup.send("\n".join(lines),
                                    ephemeral=True
                                    )

@bot.tree.command(
    name="unregister",
    description="Unregister an AoE2 profile"
)
@app_commands.describe(profile_id="Your AoE2 Companion profile ID")
async def unregister(
        interaction: discord.Interaction,
        profile_id: int,
):
    success = db.remove_member(
        interaction.guild.id,
        interaction.user.id,
        profile_id,
    )

    if success:
        await interaction.response.send_message(
            f"Unregistered AoE2 profile `{profile_id}`.",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            f"Your AoE2 profile `{profile_id}` is not registered.",
            ephemeral=True
        )

@bot.tree.command(
    name="privileged_register",
    description="Register an AoE2 profile for another member"
)
@app_commands.describe(
    user="Discord member to register",
    profile_id="AoE2 Companion profile ID"
)
@app_commands.checks.has_role('PK99 AoE2 Bot')
async def privileged_register(
        interaction: discord.Interaction,
        user: discord.Member,
        profile_id: int,
):
    success = db.add_member(
        interaction.guild.id,
        user.id,
        profile_id,
        privileged_addition = True,
    )

    if success:
        await interaction.response.send_message(
            f"Registered AoE2 profile `{profile_id}` for {user.mention}.",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            "That AoE2 profile is already registered.",
            ephemeral=True
        )

@bot.tree.command(
    name="privileged_unregister",
    description="Unregister an AoE2 profile for another member"
)
@app_commands.describe(
    user="Discord member to unregister",
    profile_id="AoE2 Companion profile ID"
)
@app_commands.checks.has_role('PK99 AoE2 Bot')
async def privileged_unregister(
        interaction: discord.Interaction,
        user: discord.Member,
        profile_id: int,
):
    success = db.remove_member(
        interaction.guild.id,
        user.id,
        profile_id,
        remove_privileged_addition = True,
    )

    if success:
        await interaction.response.send_message(
            f"Unregistered AoE2 profile `{profile_id}` from {user.mention}.",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            "That AoE2 profile is not registered to that member.",
            ephemeral=True
        )

@bot.tree.command(
    name="set_spectate_channel",
    description="Set this channel for spectate messages"
)
@app_commands.checks.has_role('PK99 AoE2 Bot')
async def set_spectate_channel(interaction: discord.Interaction):
    guild_id = interaction.guild.id
    channel_id = interaction.channel.id

    db.set_spectate_channel(guild_id, channel_id)

    bot.spectate_channel = interaction.channel

    await interaction.response.send_message(
        f"Spectate channel set to {interaction.channel.mention}.",
        ephemeral=True
    )

@bot.tree.command(
    name="set_lobby_channel",
    description="Set this channel for lobby messages"
)
@app_commands.checks.has_role('PK99 AoE2 Bot')
async def set_lobby_channel(interaction: discord.Interaction):
    guild_id = interaction.guild.id
    channel_id = interaction.channel.id

    db.set_lobby_channel(guild_id, channel_id)

    bot.lobby_channel = interaction.channel

    await interaction.response.send_message(
        f"Lobby channel set to {interaction.channel.mention}.",
        ephemeral=True
    )

@bot.tree.command(
    name="balance_lobby",
    description="Calculate the most balanced teams for a lobby"
)
@app_commands.describe(lobby_id="ID of lobby to balance")
async def balance_lobby(
    interaction: discord.Interaction,
    lobby_id: int,
):
    await interaction.response.defer()

    result = lobby_handler.balance_lobby(lobby_id)

    if result is None:
        await interaction.followup.send(
            f"Could not balance lobby `{lobby_id}`. "
            "Check that it exists, has at least two players, "
            "and every player has a rating.",
            ephemeral=True,
        )
        return

    team_a_text = "\n".join(
        f"• {p['name']} ({p['rating']})"
        for p in result["team_a"]
    )

    team_b_text = "\n".join(
        f"• {p['name']} ({p['rating']})"
        for p in result["team_b"]
    )

    message = (
        f"**Balanced Teams — Lobby `{lobby_id}`**\n\n"
        f"**Team 1** — Average Elo: {result['average_a']:.1f}\n"
        f"{team_a_text}\n\n"
        f"**Team 2** — Average Elo: {result['average_b']:.1f}\n"
        f"{team_b_text}\n\n"
        f"**Average Elo difference:** "
        f"{result['elo_difference']:.1f}"
    )

    await interaction.followup.send(message)
