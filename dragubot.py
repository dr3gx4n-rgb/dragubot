# -*- coding: utf-8 -*-
import asyncio
import os
import random
import sys
import time
import platform
import signal
import traceback
import io
import re
import urllib.parse
from datetime import datetime
from typing import List, Dict, Optional

try:
    from telegram import Update, Bot, ChatMemberUpdated
    from telegram.ext import Application, MessageHandler, ChatMemberHandler, filters, ContextTypes
    from telegram.error import RetryAfter, TelegramError, NetworkError, TimedOut, Conflict
except ImportError:
    print("Run: pip install python-telegram-bot==20.7")
    sys.exit(1)

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# ==============================================================================
# COLOR LOGGER
# ==============================================================================

class Logger:
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    MAGENTA = "\033[95m"
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"

    @staticmethod
    def info(msg):      print(f"{Logger.CYAN}[{datetime.now().strftime('%H:%M:%S')}] [INFO] {msg}{Logger.RESET}")
    @staticmethod
    def success(msg):   print(f"{Logger.GREEN}[{datetime.now().strftime('%H:%M:%S')}] [OK] {msg}{Logger.RESET}")
    @staticmethod
    def error(msg):     print(f"{Logger.RED}[{datetime.now().strftime('%H:%M:%S')}] [ERR] {msg}{Logger.RESET}")
    @staticmethod
    def warn(msg):      print(f"{Logger.YELLOW}[{datetime.now().strftime('%H:%M:%S')}] [WARN] {msg}{Logger.RESET}")
    @staticmethod
    def banner(msg):    print(f"\n{Logger.BOLD}{Logger.CYAN}{'='*65}\n{msg.center(65)}\n{'='*65}{Logger.RESET}\n")
    @staticmethod
    def heartbeat():    print(f"{Logger.DIM}{Logger.MAGENTA}[HEARTBEAT] V4 IS ALIVE @ {datetime.now().strftime('%H:%M:%S')}{Logger.RESET}")

# ==============================================================================
# CONFIGURATION
# ==============================================================================

class Config:
    VERSION    = "4.0.0"
    CODE_NAME  = "ULTIMATE SWARM"
    OWNER_ID   = 5621481813
    DEFAULT_PREFIX = "."

    SLEEP_FAST   = 0.0
    SLEEP_NORMAL = 0.0
    SLEEP_SLOW   = 0.0
    HEARTBEAT_INTERVAL = 300

    GLITCH_POOLS = [
        ["▓","▒","░","█","▄","▀","𐄂","▰","▱","◼","◻","◤","◢","◣","◥"],
        ["☣️","☢️","⚠️","🌀","🛰️","⛓️","🔗","⚙️","🛠️","🔧","🔨","⚒️","🪚"],
        ["⚔️","🔱","🗡️","🏹","🛡️","🪓","🔫","🧨","💣","💥","🔥","❄️"],
        ["🩸","💉","🧬","🧪","🧫","⚗️","🔭","🔬","🛰️","🚀","🛸","👾"],
    ]

    EMOJI_POOLS = [
        ["🔥","💥","☄️","🌋","⚡","🌩️","⛈️","🌪️","💨","🌊","❄️"],
        ["💀","☠️","👻","👺","🧟","🧛","👽","👾","🤖","🎃","👹"],
        ["💎","🔮","🧿","✨","🌟","⭐","💫","🔥","👑","💍","💯"],
        ["🦅","🦂","🦍","🐉","🐲","🦁","🐅","🐆","🐺","🦊","🐍"],
    ]

    TIGER_EMOJIS = ["🐅","🦁","🐆","🐾","🐺","🦅","🦂","🦍","🐍","🐊","🦖","🦕"]
    FLAG_EMOJIS  = ["🇮🇳","🏴‍☠️","🚩","🇦🇺","🇯🇵","🇷🇺","🇺🇸","🇬🇧","🇩🇪","🇮🇹","🇫🇷","🇨🇦"]
    CLOCK_EMOJIS = ["🕛","🕒","🕕","🕘","⌛","⏳","⏱️","⏲️","🕰️","🕙","🕚","🕛"]

# ==============================================================================
# STATE MANAGER
# ==============================================================================

class V4State:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.prefix      = Config.DEFAULT_PREFIX
        self.start_time  = datetime.now()
        self.owner_id    = Config.OWNER_ID
        self.admins: set = set()

        # Bot objects (actual Bot, not User)
        self.leader_bot:  Optional[Bot]         = None
        self.leader_app:  Optional[Application] = None
        self.worker_bots: List[Bot]              = []
        self.worker_apps: List[Application]      = []

        # Per-group tasks  {chat_id: {task_type: [Task, ...]}}
        self.group_tasks: Dict[int, Dict[str, List[asyncio.Task]]] = {}

        # Stats
        self.total_messages     = 0
        self.total_name_changes = 0
        self.active_raids       = 0

        # Enemy bots per group
        self.enemy_bots: Dict[int, List[Dict]] = {}

        # Autoreact: {chat_id: emoji}
        self.autoreact_chats: Dict[int, str] = {}

        # RR / CRR reply tracking: {chat_id: [current_reply_target_msg_id]}
        self.rr_reply_targets:  Dict[int, list] = {}
        self.crr_reply_targets: Dict[int, list] = {}

        # Seen users per group for tagall: {chat_id: set of user_ids}
        self.seen_users: Dict[int, set] = {}

        # Message counts for topspammer: {chat_id: {user_id: count}}
        self.msg_counts: Dict[int, Dict[int, int]] = {}

        # Anti-bot: set of chat_ids where antibot is active
        self.antibot_chats: set = set()

        # Welcome messages: {chat_id: text}
        self.welcome_msgs: Dict[int, str] = {}

        # Mirror relay: {source_chat_id: dest_chat_id}
        self.mirror_relays: Dict[int, int] = {}

        # YT search results: {chat_id: [(title, url, vid_id), ...]}
        self.yt_results: Dict[int, list] = {}

        # Auto-reply rules: {chat_id: {trigger: response}}
        self.autoreply_rules: Dict[int, Dict[str, str]] = {}

        # Shadowbanned users: {chat_id: set of user_ids}
        self.shadowbanned: Dict[int, set] = {}

        # Spamshield blocked words: {chat_id: set of words}
        self.spamshield_words: Dict[int, set] = {}

        # Echo flood (re-send every message): set of chat_ids
        self.echo_chats: set = set()

        # Quote flood (styled re-quote every message): set of chat_ids
        self.quoteflood_chats: set = set()

        # Reaction spam (react to every message): set of chat_ids
        self.reaction_spam_chats: set = set()

        # Watch keywords: {chat_id: {keyword: admin_user_id}}
        self.watch_keywords: Dict[int, Dict[str, int]] = {}

        # Snipe cache: {chat_id: {message_id: (author, text, timestamp)}}
        self.snipe_cache: Dict[int, dict] = {}

        # Edit-sniper active chats
        self.editsnipe_chats: set = set()

        # All chats bots have seen (for broadcast/scan)
        self.known_chats: set = set()

        # Trivia game: {chat_id: {answer, question}}
        self.trivia_active: Dict[int, dict] = {}

        # Trivia scores: {chat_id: {user_id: score}}
        self.trivia_scores: Dict[int, Dict[int, int]] = {}

        # Captcha: set of chat_ids where captcha is enabled
        self.captcha_chats: set = set()

        # Pending captchas: {chat_id: {user_id: {answer, msg_id}}}
        self.pending_captchas: Dict[int, Dict[int, dict]] = {}

        # Warn system: {chat_id: {user_id: count}}
        self.warn_counts: Dict[int, Dict[int, int]] = {}

        # AFK mode: None = not AFK, string = AFK reason message
        self.afk_msg: Optional[str] = None

        # Personal notepad: {name: text}
        self.notes: Dict[str, str] = {}

        # NC per-bot delay after a successful name change (seconds)
        # Lower = faster rotation. Telegram RetryAfter acts as the real brake.
        self.nc_switch_delay: float = 0.0

        # Global delay injected between every message in spam/flood/raid loops
        self.cmd_delay: float = 0.001

        # RR / spam texts (overwritten in bootstrapper)
        self.rr_texts  = [
            "{target} AʟɴC WᴀʟE FᴏɴT Mᴇ TᴇʀI MᴀA CʜᴏᴅᴜɴɢA🌙🤍",
            "{target} 𝙏𝙚𝙧𝙞 𝙢𝙖𝙖 𝙠𝙝𝙖𝙮𝙚 𝙛𝙧𝙞𝙚𝙙 𝙧𝙞𝙘𝙚 𝙘𝙝𝙪𝙙𝙠𝙚 𝙗𝙤𝙡𝙚 𝙬𝙤𝙬 𝙣𝙞𝙘𝙚 🤣🤣🤣🔪🔪💀",
            "{target} Teri Nani cud gyi dham dham dham  🥁🥁🥁😍🔊🥁🥁",
            "{target} 73r! m44 rnd! I̸S̸E̸ S̸O̸L̸V̸E̸ K̸R̸ V̸A̸R̸N̸A̸ C̸H̸U̸D̸ J̸̸A̸̸🤮",
            "{target} देखो बेटा हमें tiger group कहते है ऑनलाइन गुंडे है 😂😂🔥🔥🤟🏻🤟🏻 space से तेरी मां chodne आए है 😂😂🔥💪🏻",
            "{target} 𝐎ʸᵉᵉᵉᵉᵉ 𝐊ᵃˡⁱ  𝐊ᵘᵗⁱʸᵃ 𝐁ᵉᵗᵉ 𝐀ᵇᵇ तेरी माँ को गंगा नदी में 𝐂ᴏᴅᴜɴɢᴀ😆🤲",
            "{target} oy try maa kuttiya hlo oy tri maa kuttiya hlo🔥🙌🏿🔥🙌🏿🙌🏿🔥🙌🏿🔥🙌🏿🔥🙌🏿🔥",
            "{target} 𝐓𝚎𝚛ɪ 𝐌𝙰𝙰 𝐀ᴛᴀɴᴋ𝐖ᴀᴅ𝐈 ★★🎀😭😩",
            "{target} Tiger ग्रुप से पंगा mtlb teri गांड में डंडा 😂🔥💔",
            "{target} Teri maa ki chut maarne ke baad reaction :🤭😌😎🤤😎🤤🤭🤤😎😂😂🔥💔😂😌😂🤤🔥🤭😂🤭😂😌😂",
            "{target} चप्पल खा रंडीके🔥🩴",
            "{target} काले Doraemon रोता reh",
            "{target} 𝐂ʜʟ 𝐇ᴀʀᴍᴢᴀᴅ𝐈 𝐊ᴇ लड़के 💛🤍🩵",
            "{target} 𝐎ʸᵉᵉᵉᵉᵉ 𝐊ᵃˡⁱ  𝐊ᵘᵗⁱʸᵃ 𝐁ᵉᵗᵉ 𝐀ᵇᵇ तेरी माँ को गंगा नदी में 𝐂ᴏᴅᴜɴɢᴀ😆🤲",
            "{target} 😂😂😂Try ma randy 😂😂😂",
            "{target} 𝑲𝒚𝒂 𝒓𝒆 𝒎𝒂𝒅𝒉𝒆𝒓𝒄𝒉𝒐𝒅 𝒇𝒚𝒕𝒆𝒓 𝒃𝒂𝒏𝒆𝒈𝒂😝😝",
            "{target} 𝐇𝐞𝐥𝐥𝐨 𝐡𝐞𝐥𝐥𝐨 𝐭𝐠 𝐧𝐜 𝐝𝐮 𝐤𝐲𝐚?🤮",
            "{target} Teri maa ki chut maarne ke baad reaction :🤭😌😎🤤😎🤤🤭🤤😎😂😂🔥💔😂😌😂🤤🔥🤭😂🤭😂😌😂",
            "{target} 𝑲𝒚𝒂 𝒓𝒆 𝒎𝒂𝒅𝒉𝒆𝒓𝒄𝒉𝒐𝒅 𝒇𝒚𝒕𝒆𝒓 𝒃𝒂𝒏𝒆𝒈𝒂😝😝",
            "{target} ᵀᵉʳⁱ ᵐᵏᶜ ᵐᵉ झंडू बाम 𝙇𝙖𝙜𝙖 𝙙𝙪 𝙙𝙖𝙧𝙙 𝙣𝙝𝙞 𝙠𝙖𝙧𝙚𝙜𝙞 चुदते वक़्त 😅🔥😅🔥 देखो देखो गंडमारी पिस्टल 🥀💔😨",
            "{target} इधर 🤢 आ 𝙩𝙪𝙟𝙝𝙚 𝙘𝙥 फ़ाइटर 𝙗𝙖𝙣𝙖𝙪 𝙇𝙖𝙣𝙜𝙙𝙞🤢 𝙘𝙝𝙪𝙙𝙖😂🔥कमजोर 𝙥𝙞𝙡𝙡𝙡𝙖🎀",
            "{target} Teri mummy को चोदके ̷r̷a̷̷n̷̷d̷̷i̷ बना दूंगा hehehe 🤣🩷✌",
            "{target} ᵀᵉʳⁱ ᵐᵏᶜ ᵐᵉ झंडू बाम 𝙇𝙖𝙜𝙖 𝙙𝙪 𝙙𝙖𝙧𝙙 𝙣𝙝𝙞 𝙠𝙖𝙧𝙚𝙜𝙞 चुदते वक़्त 😅🔥😅🔥 देखो देखो गंडमारी पिस्टल 🥀💔😨",
            "{target} Array yeh kaise Kia mc ⛏ 🍟⛏ 😂😂Teri maa 100% 💯 rndi h kya sch bata 😡💰",
            "{target} ᴛᴇʀᴀ ʙᴀᴀᴘ ᴄᴀʀᴘᴀɴᴛᴇʀ 🪚",
            "{target} ᴛʀʏ ᴅᴀᴅɪ sʟᴜᴛ⚀︎",
            "{target} ʏᴏᴜʀ ᴍᴏᴍ ᴡʜᴏʀᴇ👞",
            "{target} ɢᴜʟᴀᴍ ɢᴀɴᴅ ᴋᴀ ᴊᴏʀ ʟɢᴀ😆",
            "{target} ʜᴠᴀʙᴀᴀᴢ ᴄʜᴜᴅᴋᴇ ᴍʀᴀ🧖",
            "{target} ʀᴀɴᴅɪ ᴋɪ ᴘᴀɪᴅᴀɪsʜ💔",
            "{target} ᴛᴇʀɪ ᴍᴀᴀ ᴋɪ ᴄʜᴜᴛ ᴍᴇ ᴘᴀɪʀ 🦶",
            "{target} घिनौनी रंडी के बच्चे तु बात बात पर अपनी माँ क्यूँ चुदवाता है मादरचोद",
            "{target} Chup kali maa ke रण्डी बच्चे",
            "{target} Chl Harmzadi Ke लड़के",
            "{target} Trymaa ki chut mein labubu",
            "{target} khadi ho ब्राह्मण guru दक्षिणा me mera lund pakad",
            "{target} Teri माँ के भोसड़े पर इतने बल्ले मारूंगा की IPL जीत जायेगी",
            "{target} Dar mat pagli bas piche se karenge",
            "{target} काले Doraemon रोता reh",
            "{target} NEKAL MADARCHOD",
            "{target} Yar apni ma mt nungy kr",
            "{target} randycy तेरी माँ ke बुर me न्युक phod dunga",
            "{target} end portal bn gya ab try ma iske andar chudegi",
            "{target} Teri takli maa ke sar pr per rkhkr bolunga jutte saaf kr rndy",
            "{target} jhutt bolke bachega tmkc Rndyke",
            "{target} क्या रे Chai Wale Ke Ladke बनाऊ तुझे Fyter",
            "{target} Teri mummy or papa kal accident me mar jaye",
            "{target} जब मैं तेरी माँ को जम कर चोदूंगा तो तेरी माँ रहम की भीख मांगेगी Samjha",
            "{target} oye rndi ke ldke भगा to teri maa चमार जाति ki राँड",
            "{target} सुबह शाम Teri माँ नंगी होगी",
            "{target} क्या सोचा है तेरे जैसे MajDuR के लिए अपना TiMe wAsTe करुंगा Eww निकाल MaDaRchOd के धुर",
            "{target} CHUP RNDIKE",
            "{target} 100% TERI MAA KA GULABHI BOSHDA HACK KARLIYA",
            "{target} तुझ जैसे लोगो की Maa Ki Chut Mein अम्बुजा Cement से majboot ghar bna dena chahiye",
            "{target} 𝑲𝒚𝒂 𝒓𝒆 𝒎𝒂𝒅𝒉𝒆𝒓𝒄𝒉𝒐𝒅 𝒇𝒚𝒕𝒆𝒓 𝒃𝒂𝒏𝒆𝒈𝒂😝😝",
            "{target} 𝐇𝐞𝐥𝐥𝐨 𝐡𝐞𝐥𝐥𝐨 𝐭𝐠 𝐧𝐜 𝐝𝐮 𝐤𝐲𝐚?🤮",
            "{target} 𝑨𝒂 𝒎𝒂𝒅𝒉𝒆𝒓𝒄𝒉𝒐𝒅 𝒕𝒆𝒓𝒆𝒌𝒐 𝒕𝒈 𝒇𝒚𝒕𝒊𝒏𝒈 𝒔𝒊𝒌𝒉𝒂𝒕𝒂🦧",
            "{target} 𝑲𝒚𝒂 𝒉𝒖𝒂 𝒄𝒐𝒗𝒆𝒓 𝒏𝒉𝒊 𝒉𝒐𝒓𝒂 𝒌𝒚𝒂🥴",
            "{target} 𝑩𝒂𝒂𝒑 𝒔𝒆 𝒃𝒉𝒊𝒅𝒆𝒈𝒂 𝒕𝒐 𝒄𝒉𝒖𝒅𝒆𝒈𝒂 𝒉𝒊 𝒏𝒂 𝒓𝒏𝒅𝒊𝒌𝒆🤒",
            "{target} 𝑻𝒆𝒓𝒊 𝒎𝒂𝒂 𝒌𝒊 𝒎𝒂𝒙𝒊 𝒎𝒆 15 𝒓𝒐𝒄𝒌𝒆𝒕 𝒍𝒂𝒖𝒏𝒄𝒉𝒆𝒓 𝒍𝒂𝒖𝒏𝒄𝒉🧨",
            "{target} 𝑷𝒚 𝒄𝒉𝒂𝒍𝒂𝒏𝒂 𝒔𝒊𝒌𝒉𝒂𝒖 𝒌𝒚𝒂 𝒃𝒆𝒕𝒂🥱🥱",
            "{target} 𝑻𝒆𝒓𝒊 𝒎𝒎𝒚 𝒎𝒂𝒏𝒈𝒂𝒍 𝒃𝒂𝒛𝒂𝒓 𝒎𝒆 𝒏𝒂𝒏𝒈𝒊 𝒉𝒐𝒕𝒊 𝒉🤣",
            "{target} 𝑱𝒂𝒃 𝒈𝒂𝒂𝒏𝒅 𝒎𝒆 𝒏𝒉𝒊 𝒕𝒉𝒂 𝒈𝒖𝒅𝒂 𝒇𝒊𝒓 𝒌𝒚𝒖 𝒃𝒊𝒄𝒉 𝒎𝒆 𝒌𝒖𝒅𝒂🤔",
            "{target} 𝑻𝒆𝒓𝒊 𝒏𝒂𝒏𝒊 𝒄𝒉𝒖𝒅 𝒈𝒚𝒊 𝒅𝒉𝒂𝒎 𝒅𝒉𝒂𝒎 𝒅𝒉𝒂𝒎 𝒅𝒉𝒂𝒎 𝒅𝒉𝒂𝒎🕷️",
            "{target} 𝑻𝒆𝒓𝒊 𝒄𝒉𝒖𝒅𝒂𝒊 𝒂𝒃 𝒏𝒉𝒊 𝒓𝒖𝒌𝒆𝒈𝒊 𝒃𝒆𝒕𝒂🛑",
            "{target} 𝑰𝒕𝒏𝒆 𝒎𝒆 𝒉𝒊 𝒈𝒂𝒂𝒏𝒅 𝒇𝒂𝒕 𝒈𝒚𝒊🤣",
            "{target} 𝑮𝒄 𝒔𝒆𝒆𝒏 𝒍𝒆 𝒎𝒂𝒅𝒉𝒆𝒓𝒄𝒉𝒐𝒅 𝒃𝒂𝒈𝒉 𝒎𝒂𝒕🤢",
            "{target} 𝑻𝒆𝒓𝒊 𝒎𝒂𝒂 𝑨𝒏𝒂𝒓𝒌𝒂𝒍𝒊👙",
            "{target} 𝑻𝒆𝒓𝒊 𝒎𝒂𝒂 𝒕𝒂𝒌𝒍𝒊🕶️",
            "{target} 𝑻𝒎𝒌𝒄",
            "{target} 𝑻𝒃𝒌𝒄",
            "{target} 𝑲𝒂𝒓 𝒏𝒂 𝒇𝒚𝒕🎮",
            "{target} 𝑲𝒚𝒂 𝒕𝒆𝒓𝒊 𝒎𝒂𝒂 𝒃𝒐𝒕?🍑",
            "{target} 𝑻𝒆𝒍𝒆 𝒑𝒓 𝒏𝒄 𝒌𝒂𝒓𝒏𝒂 𝒔𝒊𝒌𝒉𝒂𝒖?🗣️",
            "{target} 𝑩𝒂𝒈𝒉 𝒌𝒚𝒖 𝒓𝒂𝒉𝒂 𝒉𝒂𝒊🤑",
            "{target} 𝑨𝒂 𝒕𝒆𝒓𝒊 𝒎𝒂𝒂 𝒌𝒐 𝒑𝒚 𝒔𝒊𝒌𝒉𝒂𝒕𝒂🙇‍♂️",
            "{target} 𝑲𝒉𝒂𝒚𝒆 𝒃𝒖𝒓𝒈𝒆𝒓 𝒖𝒔𝒌𝒊 𝒃𝒉𝒆𝒏 𝒄𝒉𝒖𝒅𝒆 𝒈𝒉𝒓 𝒈𝒉𝒓🏃‍♀️",
            "{target} 𝑻𝒆𝒓𝒊 𝒎𝒂𝒂 𝒌𝒐 𝒃𝒂𝒅 𝒕𝒐𝒖𝒄𝒉 𝒌𝒓𝒖?",
            "{target} Oye Tera baap diwali pe diye 🪔 bechta h na 😹🔥😹🔥😹",
            "{target} 𝙂𝙍𝙄𝘽 𝙈𝘼 𝙆 𝘽𝘼𝘾𝙃𝙔 𝙂𝙃𝘼𝙍 𝙈𝙀 𝘼𝙏𝙏𝘼 𝙇𝙀 𝘼𝘼?",
            "{target} Teri 🤣 takli 😘 maa 😹 ke 🤡 sar 😂 pr 🤩 per 😍 rkhkr 🤣 bolunga 😘 jutte 😹 saaf 🤡 kr 😂 rndy 😍",
            "{target} Ladhega? Teri ma codke mitti me miladenge hum😂🔥🤸🏻👍🏾🤸🏻😂🔥🙏🏻🙏??😂🤸🏻🔥",
            "{target} 𝗧𝗘𝗥𝗜 𝗕𝗔𝗛𝗘𝗡 𝗞𝗘 𝗕𝗢𝗦𝗗𝗘 𝗠𝗘𝗜 𝗛𝗔𝗜𝗥 𝗗𝗥𝗬𝗘𝗥 𝗖𝗛𝗔𝗟𝗔 𝗗𝗨𝗡𝗚𝗔𝗔💥🔥🔥",
            "{target} 𝐓𝐄𝐑𝐈 𝐌𝐀𝐀 𝐊𝐈 𝐂𝐇𝐔𝐓 𝐌𝐄 𝐂𝐇𝐀𝐍𝐆𝐄𝐒 𝐂𝐎𝐌𝐌𝐈𝐓 𝐊𝐑𝐔𝐆𝐀 𝐅𝐈𝐑 𝐓𝐄𝐑𝐈 𝐁𝐇𝐄𝐄𝐍 𝐊𝐈 𝐂𝐇𝐔𝐓 𝐀𝐔𝐓𝐎𝐌𝐀",
            "{target} 𝐂𝐇𝐀𝐋 𝐓𝐄𝐑𝐄 𝐁𝐀𝐀𝐏 𝐊𝐎 𝐁𝐇𝐄𝐉 𝐓𝐄𝐑𝐀 𝐁𝐀𝐒𝐊𝐀 𝐍𝐇𝐈 𝐇𝐄 𝐏𝐀𝐏𝐀 𝐒𝐄 𝐋𝐀𝐃𝐄𝐆𝐀 𝐓𝐔?",
            "{target} 𝘼𝘽𝙀 𝙏𝙀𝙍𝙄 𝘽𝙀𝙃𝙀𝙉 𝙆𝙊 𝘾𝙃𝙊𝘿𝙐 𝙍𝘼𝙉𝘿𝙄𝙆𝙀 𝙋𝙄𝙇𝙇𝙀 𝙆𝙐𝙏𝙏𝙀 𝙆𝙀 𝘾𝙃𝙊𝘿𝙀 😂❤️👻🔥",
            "{target} ᴘᴀɢᴀʟ sᴀʟᴇ ʜᴀᴡᴀʙᴀᴢɪ ᴋᴀʀᴇɢᴀ🤸🏻‍♂️😂",
            "{target} ᴋᴜᴛᴛᴇ ɢᴜʟᴀᴍɪ ᴋʀ ?",
            "{target} 𝐁𝐇𝐀𝐆𝐍𝐀 𝐍𝐘 𝐇 ̷M̷̷A̷̷D̷̷A̷̷R̷̷C̷̷H̷̷O̷̷D̷ 𝐓𝐄𝐑𝐈 𝐌𝐀 𝐌𝐀𝐑 𝐃𝐔𝐍𝐆𝐀 𝐁𝐇𝐀𝐆𝐀 𝐓𝐎𝐇😤👻",
            "{target} 𝐂𝐏 𝐊𝐀𝐑  𝐆𝐀𝐑𝐈𝐁 𝐁𝐇𝐀𝐀𝐆 𝐌𝐀𝐓 𝐂𝐇𝐎𝐓𝐄𝐘😂🩶✌🏻",
            "{target} 𝐘𝐀𝐀𝐑 𝐁𝐇𝐀𝐆 𝐊𝐀𝐈𝐒𝐄 𝐑𝐇𝐄 𝐇𝐎 𝐆𝐀𝐑𝐈𝐁𝐎😤👻🩷",
            "{target} ̷C̷̷H̷̷U̷̷D̷̷K̷̷E̷ 𝐒𝐏𝐀𝐌? 𝐘𝐀𝐇𝐈 𝐀𝐔𝐊𝐀𝐓 𝐇 𝐓𝐄𝐑𝐈 𝐆𝐀𝐑𝐈𝐁🤣🩵🙌🏼",
            "{target} 𝐓𝐄𝐑𝐈 𝐌𝐀𝐀 𝐊𝐈 ̷C̷̷H̷̷U̷̷T̷ 𝗠𝗘 𝐋𝐎U𝐃𝐀 ̷M̷̷A̷̷D̷̷A̷̷R̷̷C̷̷H̷̷O̷̷D̷🤣🩷🤚🏼",
            "{target} TERE MAA KO LASSI PILA K CHODA GYA🤣🔥",
            "{target} 𝐓𝐔𝐌 𝐁𝐈𝐇𝐀𝐑𝐈𝐘𝐎𝐍 𝐊𝐈 𝐌𝐀𝐀 𝐊𝐎 𝐌𝐔𝐌𝐁𝐀𝐈 𝐌𝐄 𝐋𝐀𝐀𝐊𝐄 𝐂𝐇𝐎𝐃𝐔𝐍𝐆𝐀🩷",
            "{target} 𝐒𝐈𝐒𝐈 𝐁𝐇𝐀𝐑𝐈 𝐆𝐔𝐋𝐀𝐀𝐁🥀  𝗞𝗜 𝐏𝐀𝐓𝐇𝐀𝐑 𝐒𝐄 𝐓𝐎𝐃 𝐃𝐔 😋✨ 💘𝘛𝘜𝘑𝘏𝘌 𝐓𝐎 𝐊𝐘𝐀 тєяι 𝐁𝐇𝐄𝐍 𝐊𝐎 𝐁𝐇𝐈 ᑕᕼOᗪ 𝐃𝐔❣️",
            "{target} BAAP DADA NA VI KBHI SPAM KEYA HAI?",
            "{target} TERI AMMA KO BOL PEECHA SE SPAM KRA",
            "{target} 𝐓𝐄𝐑𝐈 𝐌𝐀𝐀 𝐊𝐈 ̷C̷̷H̷̷U̷̷T̷ 𝗠𝗘 𝐋𝐎U𝐃𝐀 ̷M̷̷A̷̷D̷̷A̷̷R̷̷C̷̷H̷̷O̷̷D̷🤣🩷🤚🏼",
            "{target} 𝐑𝐄𝐏𝐋𝐘 𝐊𝐀𝐑 𝐆𝐀𝐑𝐈𝐁 𝐃𝐀𝐑 𝐊𝐘𝐔 𝐑𝐀𝐇𝐀 𝐇?😂🤙🏼🤍",
            "{target} 𝐂𝐇𝐀𝐋 𝐓𝐄𝐑𝐈 𝐌𝐀 ̷C̷̷H̷̷O̷̷D̷̷U̷ 𝐏𝐀𝐓𝐀𝐊 𝐏𝐀𝐓𝐀𝐊 𝐊𝐄🤣👻🩶",
            "{target} ̷C̷̷H̷̷U̷̷D̷̷K̷̷E̷ 𝐒𝐏𝐀𝐌? 𝐘𝐀𝐇𝐈 𝐀𝐔𝐊𝐀𝐓 𝐇 𝐓𝐄𝐑𝐈 𝐆𝐀𝐑𝐈𝐁🤣🩵🙌🏼",
            "{target} 𝐂𝐏 𝐊𝐀𝐑  𝐆𝐀𝐑𝐈𝐁 𝐁𝐇𝐀𝐀𝐆 𝐌𝐀𝐓 𝐂𝐇𝐎𝐓𝐄𝐘😂🩶🤚🏼",
        ]

        self.spam_msgs = [
            "{target}𝐂𝐇𝐀𝐀𝐑 𝐂𝐇𝐀𝐕𝐀𝐍𝐍𝐈 𝐆𝐇𝐎𝐃𝐄 𝐓𝐄𝐑𝐈 𝐌𝐀 𝐌𝐄𝐑𝐄 𝐋𝐎𝐃𝐄 𝐏𝐑  _____/𒀸💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ　　　　 ㅤㅤㅤ ㅤㅤ ㅤ{target}𝐂𝐇𝐀𝐀𝐑 𝐂𝐇𝐀𝐕𝐀𝐍𝐍𝐈 𝐆𝐇𝐎𝐃𝐄 𝐓𝐄𝐑𝐈 𝐌𝐀 𝐌𝐄𝐑𝐄 𝐋𝐎𝐃𝐄 𝐏𝐑  _____/𒀸💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ　　　　 ㅤㅤㅤ ㅤㅤ ㅤ{target}𝐂𝐇𝐀𝐀𝐑 𝐂𝐇𝐀𝐕𝐀𝐍𝐍𝐈 𝐆𝐇𝐎𝐃𝐄 𝐓𝐄𝐑𝐈 𝐌𝐀 𝐌𝐄𝐑𝐄 𝐋𝐎𝐃𝐄 𝐏𝐑  _____/𒀸💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ 💙 𓂃𓈒ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ　　　　 ㅤㅤㅤ ㅤㅤ ㅤ{target}𝐂𝐇𝐀𝐀𝐑 𝐂𝐇𝐀𝐕𝐀𝐍𝐍𝐈 𝐆𝐇𝐎𝐃𝐄 𝐓𝐄𝐑𝐈 𝐌𝐀 𝐌𝐄𝐑𝐄 𝐋𝐎𝐃𝐄 𝐏𝐑  _____/𒀸💙 𓂃𓈒",
            "/-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010---- /-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010---- /-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010---- /-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010---- /-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010---- /-----------------------------\u2010--------🌬🌌 {target} sᴜɴᴀ ʜᴀɪ ᴛᴇʀɪ ᴍᴀ ᴋᴏ 𝐃ʀᴀɢᴏ𝐍 ᴄʜᴏᴅᴛᴀ ʜᴀɪ  /-----------------------------\u2010----",
            "{target} की अम्मी-जान का रेपिस्ट  ~  DRAGON˚.🧋>   के अलावा कोई और नही हो सकताㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ      🎐𓍼ֶ˖ܓ",
            "{target} 𝐾𝐼 𝐵𝐴𝐻𝐸𝑁 𝐾𝐼 𝐶𝐻𝑈𝐷 𝐶𝐻𝐴𝐷𝐴𝐼 𝑀𝐸 𝐴𝐴𝑃𝐾𝐴 𝑆𝑊𝐴𝐺𝐴𝑇 𝐻𝐴𝐼 🤍☁️🌿 ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ {target} 𝐾𝐼 𝐵𝐴𝐻𝐸𝑁 𝐾𝐼 𝐶𝐻𝑈𝐷 𝐶𝐻𝐴𝐷𝐴𝐼 𝑀𝐸 𝐴𝐴𝑃𝐾𝐴 𝑆𝑊𝐴𝐺𝐴𝑇 𝐻𝐴𝐼 🤍☁️🌿 ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ {target} 𝐾𝐼 𝐵𝐴𝐻𝐸𝑁 𝐾𝐼 𝐶𝐻𝑈𝐷 𝐶𝐻𝐴𝐷𝐴𝐼 𝑀𝐸 𝐴𝐴𝑃𝐾𝐴 𝑆𝑊𝐴𝐺𝐴𝑇 𝐻𝐴𝐼 🤍☁️🌿 ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ {target} 𝐾𝐼 𝐵𝐴𝐻𝐸𝑁 𝐾𝐼 𝐶𝐻𝑈𝐷 𝐶𝐻𝐴𝐷𝐴𝐼 𝑀𝐸 𝐴𝐴𝑃𝐾𝐴 𝑆𝑊𝐴𝐺𝐴𝑇 𝐻𝐴𝐼 🤍☁️🌿 ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/",
            "ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ __{target} 𝐾𝐼 मां 𝐾𝐸 𝐶𝐻𝑈𝐷 𝑆𝐸 रक्षाबंधन 𝐾𝐼 राखी 𝐵𝐴𝐴𝑁𝐷𝐻 के उसकी 𝐶𝐻𝑈𝐷 𝐾𝐼 रखवाली 𝐾𝐴𝑅𝑈𝑁𝐺𝐴 🌸🎀💕     ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ __{target} 𝐾𝐼 मां 𝐾𝐸 𝐶𝐻𝑈𝐷 𝑆𝐸 रक्षाबंधन 𝐾𝐼 राखी 𝐵𝐴𝐴𝑁𝐷𝐻 के उसकी 𝐶𝐻𝑈𝐷 𝐾𝐼 रखवाली 𝐾𝐴𝑅𝑈𝑁𝐺𝐴 🌸🎀💕     ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ __{target} 𝐾𝐼 मां 𝐾𝐸 𝐶𝐻𝑈𝐷 𝑆𝐸 रक्षाबंधन 𝐾𝐼 राखी 𝐵𝐴𝐴𝑁𝐷𝐻 के उसकी 𝐶𝐻𝑈𝐷 𝐾𝐼 रखवाली 𝐾𝐴𝑅𝑈𝑁𝐺𝐴 🌸🎀💕     ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ __{target} 𝐾𝐼 मां 𝐾𝐸 𝐶𝐻𝑈𝐷 𝑆𝐸 रक्षाबंधन 𝐾𝐼 राखी 𝐵𝐴𝐴𝑁𝐷𝐻 के उसकी 𝐶𝐻𝑈𝐷 𝐾𝐼 रखवाली 𝐾𝐴𝑅𝑈𝑁𝐺𝐴 🌸🎀💕     ㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤㅤ~/ __{target} 𝐾𝐼 मां 𝐾𝐸 𝐶𝐻𝑈𝐷 𝑆𝐸 रक्षाबंधन 𝐾𝐼 राखी 𝐵𝐴𝐴𝑁𝐷𝐻 के उसकी 𝐶𝐻𝑈𝐷 𝐾𝐼 रखवाली 𝐾𝐴𝑅𝑈𝑁𝐺𝐴 🌸🎀💕",
        ]

    def all_bots(self) -> List[Bot]:
        """Leader + all workers as one list."""
        bots = []
        if self.leader_bot:
            bots.append(self.leader_bot)
        bots.extend(self.worker_bots)
        return bots

    def add_group_tasks(self, chat_id: int, task_type: str, tasks: List[asyncio.Task]):
        if chat_id not in self.group_tasks:
            self.group_tasks[chat_id] = {}
        if task_type in self.group_tasks[chat_id]:
            for t in self.group_tasks[chat_id][task_type]:
                try: t.cancel()
                except: pass
            self.active_raids = max(0, self.active_raids - 1)
        self.group_tasks[chat_id][task_type] = tasks
        self.active_raids += 1

    def stop_group_tasks(self, chat_id: int, task_type: str = None) -> bool:
        if chat_id not in self.group_tasks:
            return False
        if task_type:
            if task_type not in self.group_tasks[chat_id]:
                return False
            for t in self.group_tasks[chat_id][task_type]:
                try: t.cancel()
                except: pass
            del self.group_tasks[chat_id][task_type]
            self.active_raids = max(0, self.active_raids - 1)
            return True
        else:
            for tt in list(self.group_tasks[chat_id].keys()):
                for t in self.group_tasks[chat_id][tt]:
                    try: t.cancel()
                    except: pass
                self.active_raids = max(0, self.active_raids - 1)
            del self.group_tasks[chat_id]
            return True

    def stop_all_tasks(self):
        for chat_id in list(self.group_tasks.keys()):
            self.stop_group_tasks(chat_id)

    def get_stats(self) -> dict:
        delta = datetime.now() - self.start_time
        days  = delta.days
        hours, rem = divmod(delta.seconds, 3600)
        mins,  secs = divmod(rem, 60)
        uptime = (f"{days}d {hours}h {mins}m {secs}s" if days > 0
                  else f"{hours}h {mins}m {secs}s")
        return {
            "uptime":       uptime,
            "workers":      len(self.worker_bots),
            "active_raids": self.active_raids,
            "admins":       len(self.admins),
            "total_msgs":   self.total_messages,
            "total_nc":     self.total_name_changes,
        }

state = V4State()

# ==============================================================================
# MENU
# ==============================================================================

def make_menu():
    p = state.prefix
    return (
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "    👑 ⛧°.𝘹𝘋𝘳𝘢𝘨𝘰𝘯⛧°.👑\n"
        "           ♱ ᴠ4 UʟᴛɪᴍᴀᴛE ♱\n"
        "\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "\n"
        " 🌪️-⋆𐙚Nᴄ Mᴇɴᴜ⋆-🌪️\n"
        "\n"
       f"⛥ {p}ᴇᴍᴏsʜᴜғғʟᴇɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴛɪᴍᴇɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴛɪɢᴇʀɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ɢʟɪᴛᴄʜɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ʜʏᴘᴇʀɴᴄ <ɴᴀᴍᴇ>\n"
       f"⛥ {p}ғʟᴀɢɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴄᴛᴍɴᴄ <ᴄᴜsᴛᴏᴍ ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴇᴍᴏɴᴄ <ᴇᴍᴏᴊɪs>\n"
       f"⛥ {p}ɴᴄᴇᴍᴏ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ʀᴀɪɴʙᴏᴡɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴍɪʀʀᴏʀɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴄᴏᴜɴᴛᴇʀɴᴄ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ғʟᴏᴏᴅɴᴀᴍᴇ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ɴᴄʟᴏᴄᴋ [@ʙᴏᴛ / ʀᴇᴘʟʏ / ᴀᴜᴛᴏ]\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⛥ {p}sᴛᴏᴘᴇᴍᴏsʜᴜғғʟᴇɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴛɪᴍᴇɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴛɪɢᴇʀɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘɢʟɪᴛᴄʜɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘʜʏᴘᴇʀɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘғʟᴀɢɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴄᴛᴍɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴇᴍᴏɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘɴᴄᴇᴍᴏ\n"
       f"⛥ {p}sᴛᴏᴘʀᴀɪɴʙᴏᴡɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴍɪʀʀᴏʀɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴄᴏᴜɴᴛᴇʀɴᴄ\n"
       f"⛥ {p}sᴛᴏᴘғʟᴏᴏᴅɴᴀᴍᴇ\n"
       f"⛥ {p}sᴛᴏᴘɴᴄʟᴏᴄᴋ\n"
        "\n"
        "\n"
        "  ⚔️-⋆𐙚Sᴘᴀᴍ / Rᴀɪᴅ⋆-⚔️\n"
        "\n"
       f"⚝ {p}ʀʀ <ɴᴀᴍᴇ>\n"
       f"⚝ {p}ᴄʀʀ <ᴄᴜsᴛᴏᴍ ᴛᴇxᴛ>\n"
       f"⚝ {p}ғʟᴏᴏᴅ <ᴛᴇxᴛ>\n"
       f"⚝ {p}sᴘᴀᴍ <ɴᴀᴍᴇ>\n"
       f"⚝ {p}ᴄᴛᴍsᴘᴀᴍ <ᴄᴜsᴛᴏᴍ ᴛᴇxᴛ>\n"
       f"⚝ {p}ɪᴍᴘᴇʀsᴏɴᴀᴛᴇ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴍᴀssdᴍ <ᴛᴇxᴛ> (ʀᴇᴘʟʏ)\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⚝ {p}sᴛᴏᴘʀʀ\n"
       f"⚝ {p}sᴛᴏᴘᴄʀʀ\n"
       f"⚝ {p}sᴛᴏᴘғʟᴏᴏᴅ\n"
       f"⚝ {p}sᴛᴏᴘsᴘᴀᴍ\n"
       f"⚝ {p}sᴛᴏᴘᴄᴛᴍsᴘᴀᴍ\n"
       f"⚝ {p}sᴛᴏᴘɪᴍᴘᴇʀsᴏɴᴀᴛᴇ\n"
        "\n"
        "\n"
        "  📸-⋆𐙚Mᴇᴅɪᴀ Sᴘᴀᴍ⋆-📸\n"
        "\n"
       f"⛥ {p}ᴘɪᴄ (ʀᴇᴘʟʏ→ᴘғᴘ)\n"
       f"⛥ {p}ᴘғᴘʟᴏᴏᴘ (ʀᴇᴘʟʏ→ʟᴏᴏᴘ)\n"
       f"⛥ {p}ᴠɴsᴘᴀᴍ\n"
       f"⛥ {p}ᴠɪᴅsᴘᴀᴍ\n"
       f"⛥ {p}sᴛɪᴄᴋᴇʀsᴘᴀᴍ\n"
       f"⛥ {p}ɢɪғsᴘᴀᴍ\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⛥ {p}sᴛᴏᴘᴘɪᴄ\n"
       f"⛥ {p}sᴛᴏᴘᴘғᴘʟᴏᴏᴘ\n"
       f"⛥ {p}sᴛᴏᴘᴠɴsᴘᴀᴍ\n"
       f"⛥ {p}sᴛᴏᴘᴠɪᴅsᴘᴀᴍ\n"
       f"⛥ {p}sᴛᴏᴘsᴛɪᴄᴋᴇʀsᴘᴀᴍ\n"
       f"⛥ {p}sᴛᴏᴘɢɪғsᴘᴀᴍ\n"
        "\n"
        "\n"
        "  🎯-⋆𐙚Aᴛᴛᴀᴄᴋ⋆-🎯\n"
        "\n"
       f"⚝ {p}ʜᴀᴄᴋ <ᴛᴀʀɢᴇᴛ>\n"
       f"⚝ {p}ɢʜᴏsᴛᴘɪɴɢ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ғᴀᴋᴇᴛʏᴘɪɴɢ\n"
       f"⚝ {p}ғᴀᴋᴇᴏɴʟɪɴᴇ\n"
       f"⚝ {p}ᴀɴᴛɪʙᴏᴛ\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⚝ {p}sᴛᴏᴘɢʜᴏsᴛᴘɪɴɢ\n"
       f"⚝ {p}sᴛᴏᴘғᴀᴋᴇᴛʏᴘɪɴɢ\n"
       f"⚝ {p}sᴛᴏᴘғᴀᴋᴇᴏɴʟɪɴᴇ\n"
       f"⚝ {p}sᴛᴏᴘᴀɴᴛɪʙᴏᴛ\n"
        "\n"
        "\n"
        " ⛔-⋆𐙚Exᴛʀᴀs⋆-⛔\n"
        "\n"
       f"⚝ {p}ᴛᴛs <ᴛᴇxᴛ>\n"
       f"⚝ {p}sᴏɴɢ <sᴇᴀʀᴄʜ>\n"
       f"⚝ {p}ʏᴛ <sᴇᴀʀᴄʜ>\n"
       f"⚝ {p}ᴀɪʟᴏɢᴏ <ᴛᴇxᴛ>\n"
       f"⛥ {p}ᴀᴜᴛᴏʀᴇᴀᴄᴛ <ᴇᴍᴏᴊɪ>\n"
       f"⚝ {p}ᴅᴇsᴄʀɪᴘᴛɪᴏɴ <ᴛᴇxᴛ>\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⚝ {p}sᴛᴏᴘᴅᴇsᴄʀɪᴘᴛɪᴏɴ\n"
       f"⚝ {p}sᴛᴏᴘᴀʟʟ\n"
        "\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
       f"  ➤ {p}menu 2  |  {p}menu 3\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def make_menu2():
    p = state.prefix
    return (
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "    👑 ⛧°.𝘹𝘋𝘳𝘢𝘨𝘰𝘯⛧°.👑\n"
        "           ♱ ᴠ4 UʟᴛɪᴍᴀᴛE ♱\n"
        "\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "\n"
        "  😈-⋆𐙚Tʀᴏʟʟ / Cʜᴀᴏs⋆-😈\n"
        "\n"
       f"⚝ {p}sᴘᴏɪʟᴇʀ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ʀᴇᴠᴇʀsᴇ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴍᴏᴄᴋ <ᴛᴇxᴛ>\n"
        "\n"
        "\n"
        "  🎲-⋆𐙚Fᴜɴ & Tᴏᴏʟs⋆-🎲\n"
        "\n"
       f"⚝ {p}ᴄᴏɴғᴜsᴇ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ɢʟɪᴛᴄʜᴛᴇxᴛ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ʙᴀɴɴᴇʀɢᴇɴ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴄᴏᴜɴᴛᴅᴏᴡɴ <ɴ>\n"
       f"⚝ {p}ᴘᴜʀɢᴇ <ɴ>\n"
       f"⚝ {p}ᴘɪɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴛᴀɢᴀʟʟ\n"
       f"⚝ {p}ᴅɪᴄᴇ\n"
       f"⚝ {p}ᴘᴏʟʟ <ǫᴜᴇsᴛɪᴏɴ>\n"
       f"⚝ {p}ʀᴏᴀsᴛ <ɴᴀᴍᴇ>\n"
       f"⚝ {p}ʙᴀᴛᴛʟᴇ <ᴜ1> <ᴜ2>\n"
        "\n"
        "\n"
        "  🔍-⋆𐙚Sᴘʏ / Iɴꜰᴏ⋆-🔍\n"
        "\n"
       f"⚝ {p}ᴡʜᴏɪs (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴄʜᴀᴛɪɴғᴏ\n"
       f"⚝ {p}ᴛᴏᴘsᴘᴀᴍᴍᴇʀ\n"
       f"⚝ {p}ʙᴏᴛᴄʜᴇᴄᴋ (ʀᴇᴘʟʏ)\n"
        "\n"
        "\n"
        "  🖼️-⋆𐙚Mᴇᴅɪᴀ / Cʀᴇᴀᴛᴇ⋆-🖼️\n"
        "\n"
       f"⚝ {p}ǫᴜᴏᴛᴇ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴛᴇᴀʟsᴛɪᴄᴋᴇʀ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴄᴏʟᴏʀᴛᴇxᴛ <ʜᴇx> <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴍᴇᴍᴇ <ᴛᴏᴘ> | <ʙᴏᴛᴛᴏᴍ>\n"
        "\n"
        "\n"
        "  ⚙️-⋆𐙚Aᴜᴛᴏᴍᴀᴛɪᴏɴ⋆-⚙️\n"
        "\n"
       f"⚝ {p}sᴄʜᴇᴅᴜʟᴇ <sᴇᴄ> <ᴛᴇxᴛ>\n"
       f"⚝ {p}ʀᴇᴘᴇᴀᴛ <ɴ> <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴍɪʀʀᴏʀ <ᴅᴇsᴛ_ɪᴅ>\n"
       f"⚝ {p}ᴡᴇʟᴄᴏᴍᴇ <ᴛᴇxᴛ>\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⚝ {p}sᴛᴏᴘᴍɪʀʀᴏʀ\n"
       f"⚝ {p}sᴛᴏᴘᴡᴇʟᴄᴏᴍᴇ\n"
        "\n"
        "\n"
        "  👑-⋆𐙚Aᴅᴍɪɴ & Iɴꜰᴏ⋆-👑\n"
        "\n"
       f"⚝ {p}sᴜʙᴀᴅᴍɪɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴅᴇʟᴀᴅᴍɪɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴀᴅᴍɪɴʟɪsᴛ\n"
       f"⚝ {p}ᴘʀᴏᴍᴏᴛᴇʙᴏᴛs\n"
       f"⚝ {p}ʟᴇғᴛʙᴏᴛs\n"
       f"⚝ {p}ᴜᴘᴛɪᴍᴇ\n"
       f"⚝ {p}sᴛᴀᴛᴜs\n"
       f"⚝ {p}ᴘɪɴɢ\n"
       f"⚝ {p}ɪᴅ\n"
       f"⚝ {p}ᴀᴄᴛɪᴠᴇʙᴏᴛs\n"
       f"⚝ {p}sᴇᴛᴘʀᴇғɪx <sʏᴍ>\n"
       f"⚝ {p}ᴋɪᴄᴋ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ʙᴀɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴜɴʙᴀɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴍᴜᴛᴇ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴜɴᴍᴜᴛᴇ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴘʀᴏᴍᴏᴛᴇ [ᴛɪᴛʟᴇ] (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴅᴇᴍᴏᴛᴇ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴡᴀʀɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴡᴀʀɴs\n"
       f"⚝ {p}ᴄʟᴇᴀʀᴡᴀʀɴ\n"
       f"⚝ {p}ɪɴᴠɪᴛᴇʟɪɴᴋ\n"
        "\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
       f"  ➤ {p}menu  |  {p}menu 3\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def make_menu3():
    p = state.prefix
    return (
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "    👑 ⛧°.𝘹𝘋𝘳𝘢𝘨𝘰𝘯⛧°.👑\n"
        "           ♱ ᴠ4 UʟᴛɪᴍᴀᴛE ♱\n"
        "\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n"
        "\n"
        "\n"
        "  🤖-⋆𐙚AI Eɴɢɪɴᴇ⋆-🤖\n"
        "\n"
       f"⚝ {p}ᴀɪ <ǫ>\n"
       f"⚝ {p}ᴀᴜᴛᴏʀᴇᴘʟʏ <ᴛ>-><ʀ>\n"
       f"⚝ {p}ᴀᴜᴛᴏʀᴇᴘʟɪᴇs\n"
       f"⚝ {p}ᴅᴇʟᴀᴜᴛᴏʀᴇᴘʟʏ <ᴛ>\n"
        "\n"
        "\n"
        "  🛡️-⋆𐙚Sᴇᴄᴜʀɪᴛʏ⋆-🛡️\n"
        "\n"
       f"⚝ {p}ʟᴏᴄᴋᴅᴏᴡɴ\n"
       f"⚝ {p}ᴜɴʟᴏᴄᴋ\n"
       f"⚝ {p}sʜᴀᴅᴏᴡʙᴀɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}ᴜɴsʜᴀᴅᴏᴡʙᴀɴ (ʀᴇᴘʟʏ)\n"
       f"⚝ {p}sᴘᴀᴍsʜɪᴇʟᴅ <ᴡ>\n"
       f"⚝ {p}ʀᴇᴍᴏᴠᴇsʜɪᴇʟᴅ <ᴡ>\n"
       f"⚝ {p}sʟᴏᴡᴍᴏᴅᴇ <sᴇᴄ>\n"
       f"⚝ {p}ᴄᴀᴘᴛᴄʜᴀ\n"
       f"⚝ {p}sᴡɪᴛᴄʜ <sᴇᴄ>\n"
       f"⚝ {p}sᴇᴛᴅᴇʟᴀʏ <sᴇᴄ>\n"
        "\n"
        "\n"
        "  🌐-⋆𐙚Nᴇᴛᴡᴏʀᴋ⋆-🌐\n"
        "\n"
       f"⚝ {p}ʙʀᴏᴀᴅᴄᴀsᴛ <ᴛᴇxᴛ>\n"
       f"⚝ {p}sᴡᴀʀᴍᴊᴏɪɴ <ʟɪɴᴋ>\n"
       f"⚝ {p}sᴡᴀʀᴍsᴄᴀɴ\n"
       f"⚝ {p}sᴡᴀʀᴍᴀᴅᴅ\n"
       f"⚝ {p}ᴄʀᴏssᴘᴏsᴛ <ɪᴅs>\n"
        "\n"
        "\n"
        "  💣-⋆𐙚Hᴀʀᴀss / Nᴜᴋᴇ⋆-💣\n"
        "\n"
       f"⚝ {p}ɴᴜᴋᴇ [ᴛᴇxᴛ]\n"
       f"⚝ {p}ʙʟɪᴛᴢ <ᴛᴇxᴛ> [ɴ]\n"
       f"⚝ {p}ᴛᴀɢsᴛᴏʀᴍ <@ᴜ> [ɴ]\n"
       f"⚝ {p}ᴠᴏɪᴅ [ɴ]\n"
       f"⚝ {p}ᴘɪɴғʟᴏᴏᴅ\n"
       f"⚝ {p}ғᴡᴅғʟᴏᴏᴅ [ɴ]\n"
       f"⚝ {p}ᴇᴄʜᴏғʟᴏᴏᴅ\n"
       f"⚝ {p}ǫᴜᴏᴛᴇғʟᴏᴏᴅ\n"
       f"⚝ {p}ʀᴇᴀᴄᴛɪᴏɴsᴘᴀᴍ\n"
       f"⚝ {p}ᴛɪᴛʟᴇᴀᴛᴛᴀᴄᴋ <ɴᴀᴍᴇ>\n"
       f"⚝ {p}ᴅᴍғʟᴏᴏᴅ <ɴ> <ᴛᴇxᴛ>\n"
        "     ┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n"
       f"⚝ {p}sᴛᴏᴘɴᴜᴋᴇ\n"
       f"⚝ {p}sᴛᴏᴘᴛɪᴛʟᴇᴀᴛᴛᴀᴄᴋ\n"
        "\n"
        "\n"
        "  👁-⋆𐙚Mᴏɴɪᴛᴏʀ⋆-👁\n"
        "\n"
       f"⚝ {p}sɴɪᴘᴇ [ɴ]\n"
       f"⚝ {p}ᴇᴅɪᴛsɴɪᴘᴘᴇʀ\n"
       f"⚝ {p}ᴡᴀᴛᴄʜ <ᴋᴡ>\n"
       f"⚝ {p}ᴜɴᴡᴀᴛᴄʜ <ᴋᴡ>\n"
       f"⚝ {p}ᴇxᴘᴏʀᴛʟᴏɢs\n"
       f"⚝ {p}ᴀᴄᴛɪᴠɪᴛʏ\n"
       f"⚝ {p}ʙᴏᴛʀᴇᴘᴏʀᴛ\n"
       f"⚝ {p}ɢᴄʟɪsᴛ\n"
       f"⚝ {p}ɢʀᴏᴜᴘsᴛᴀᴛs\n"
        "\n"
        "\n"
        "  🎮-⋆𐙚Gᴀᴍᴇs⋆-🎮\n"
        "\n"
       f"⚝ {p}ᴛʀɪᴠɪᴀ\n"
       f"⚝ {p}ʀᴏᴜʟᴇᴛᴛᴇ\n"
       f"⚝ {p}sᴄᴏʀᴇʙᴏᴀʀᴅ\n"
        "\n"
        "\n"
        "  🎨-⋆𐙚Cʀᴇᴀᴛɪᴠᴇ⋆-🎨\n"
        "\n"
       f"⚝ {p}ᴀsᴄɪɪ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴇɴᴄʀʏᴘᴛ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ᴅᴇᴄʀʏᴘᴛ <ᴛᴇxᴛ>\n"
       f"⚝ {p}ɴᴀᴍᴇᴄᴀʀᴅ\n"
       f"⚝ {p}ғᴀᴋᴇᴄʜᴀᴛ <ᴜ1> <ᴜ2> <ᴍsɢ>\n"
       f"⚝ {p}ʏᴛᴘɪᴄᴋ <1-10>\n"
        "\n"
        "\n"
        "  🔔-⋆𐙚Uᴛɪʟɪᴛʏ⋆-🔔\n"
        "\n"
       f"⚝ {p}ᴀғᴋ <ᴍsɢ>\n"
       f"⚝ {p}ʙᴀᴄᴋ\n"
       f"⚝ {p}ʀᴇᴍɪɴᴅ <sᴇᴄ> <ᴍsɢ>\n"
       f"⚝ {p}ɴᴏᴛᴇ <ɴᴀᴍᴇ> <ᴛᴇxᴛ>\n"
       f"⚝ {p}ɢᴇᴛ <ɴᴀᴍᴇ>\n"
       f"⚝ {p}ɴᴏᴛᴇs\n"
       f"⚝ {p}ᴅᴇʟɴᴏᴛᴇ <ɴᴀᴍᴇ>\n"
        "\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
       f"  📄 Pages: {p}menu  {p}menu 2  {p}menu 3\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )

# ==============================================================================
# NAME CHANGE ENGINE — CONTINUOUS ROTATING BYPASS
# ==============================================================================
# Strategy: one master coordinator + one loop per bot share a cooldowns dict.
# When any bot hits RetryAfter the coordinator records the cooldown timestamp
# and IMMEDIATELY moves to the next available bot — title changes never pause.
# Invisible zero-width chars are appended (cycling 0-7) so Telegram never sees
# the same title twice (it silently rejects identical consecutive titles).
# ==============================================================================

class NameChangeEngine:

    @staticmethod
    def _make_tasks(chat_id: int, title_fn) -> List[asyncio.Task]:
        """
        Zero-pause NC engine — pure rate-limit-gated heap.

        KEY INSIGHT: The old code pushed bots back with SPREAD=6.2s after EVERY
        successful call, so all bots became idle simultaneously → 6s dead pause.

        New approach:
          • After success → push back in 0.02 s (fire again immediately).
          • Telegram's RetryAfter naturally gates each bot at its own time.
          • Startup stagger = T/N so bots hit rate-limits at evenly-spaced
            offsets, meaning there is ALWAYS at least one bot ready.
          • Max gap with N=9 bots and T=6 s rate-limit: 6/9 ≈ 0.67 s ✔
        """
        import heapq
        all_bots = state.all_bots()
        if not all_bots:
            return []
        n = len(all_bots)
        # ──────────────────────────────────────────────────────────────────────
        # MAXIMUM-SPEED heap engine.
        #
        # All bots start 0.05 s apart so the heap is populated immediately.
        # After every SUCCESS each bot re-queues with state.nc_switch_delay
        # (default 0.001 s — essentially instant).
        # Telegram's own RetryAfter(X) is the only real brake; the stagger
        # that keeps bots from ALL hitting RetryAfter at once emerges naturally
        # from the small 0.05 s init offsets + RetryAfter returning at
        # slightly different times per bot.
        #
        # With 9 bots and RetryAfter ≈ 6 s:
        #   max gap ≈ 6 / 9 = 0.67 s  (well under the 1–2 s user limit) ✔
        # ──────────────────────────────────────────────────────────────────────

        # ── PER-BOT INDEPENDENT TASKS ─────────────────────────────────────────
        # KEY FIX: one asyncio.Task per bot so every bot fires in TRUE PARALLEL.
        # Old single-heap-loop design serialised all bots — while bot-0 awaited
        # its HTTP call, bots 1-9 were frozen. Now each bot has its own task and
        # the event-loop interleaves all 10 network calls concurrently.
        # Result: with RetryAfter ≈ 2 s and 10 bots → 10/2 = 5 NC/sec ✔
        async def bot_loop(bot: Bot, slot: int):
            ctr = random.randint(0, 9999) + slot * 1000
            while True:
                try:
                    title = title_fn() + "\u200b" * (ctr % 8)
                    ctr  += 1
                    await bot.set_chat_title(chat_id=chat_id, title=title)
                    state.total_name_changes += 1
                    # No artificial delay — fire again the instant the call returns
                except RetryAfter as exc:
                    # Mandatory Telegram cooldown for THIS bot only
                    await asyncio.sleep(float(exc.retry_after))
                except asyncio.CancelledError:
                    return
                except (TimedOut, NetworkError):
                    await asyncio.sleep(0)   # yield once, then retry immediately
                except Exception:
                    await asyncio.sleep(0)   # yield once, then retry immediately

        tasks = [asyncio.create_task(bot_loop(b, i)) for i, b in enumerate(all_bots)]
        return tasks

    @staticmethod
    async def hyper_nc(chat_id: int, text: str):
        def fn(): return f"꧁🔱 {text} 🔱꧂"
        state.add_group_tasks(chat_id, "hyper_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def time_nc(chat_id: int, text: str):
        def fn():
            return f"{random.choice(Config.CLOCK_EMOJIS)} {text} | {datetime.now().strftime('%H:%M:%S')}"
        state.add_group_tasks(chat_id, "time_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def glitch_nc(chat_id: int, text: str):
        def fn():
            g = random.choice(random.choice(Config.GLITCH_POOLS))
            return f"{g} {text} {g}"
        state.add_group_tasks(chat_id, "glitch_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def emoji_nc(chat_id: int, text: str):
        def fn():
            em = random.choice(random.choice(Config.EMOJI_POOLS))
            return f"{em} {text} {em}"
        state.add_group_tasks(chat_id, "emoji_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def tiger_nc(chat_id: int, text: str):
        def fn():
            tg = random.choice(Config.TIGER_EMOJIS)
            return f"{tg} {text} {tg}"
        state.add_group_tasks(chat_id, "tiger_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def flag_nc(chat_id: int, text: str):
        def fn():
            fl = random.choice(Config.FLAG_EMOJIS)
            return f"{fl} {text} {fl}"
        state.add_group_tasks(chat_id, "flag_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def custom_nc(chat_id: int, text: str):
        def fn(): return f"⚡ {text} ⚡"
        state.add_group_tasks(chat_id, "custom_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def shuffle_nc(chat_id: int, text: str):
        EMO_SHUFFLE_POOL = [
            "🌀","⚡","🔥","💀","🔱","🩸","👑","💣",
            "☠️","💥","🌋","❄️","🌪️","🌊","☄️","🌩️",
            "⛈️","💨","🔮","🧿","✨","🌟","⭐","💫",
            "💎","💍","💯","🎯","🎲","🃏","🎰","🏆",
            "👹","👺","👻","🧟","🧛","👽","👾","🤖",
            "🎃","🦁","🐅","🐆","🦅","🦂","🦍","🐉",
            "🐲","🐺","🦊","🐍","🐊","🦖","🦕","🦇",
            "🕷️","🦂","🔫","🧨","⚔️","🗡️","🏹","🛡️",
            "🪓","🔱","🌑","🌒","🌓","🌔","🌕","🌖",
            "🌑","🌚","🌙","🌛","🌜","🌝","☀️","🌞",
            "🪐","🌌","🔭","🛸","🚀","🛰️","🌠","🌃",
            "⚗️","🧬","🧪","🧫","💉","🩺","🔬","🧲",
            "🪄","🎭","🎨","🎬","🎤","🎧","🎸","🎹",
            "🎺","🥁","🎻","🎷","🪗","🪘","🎵","🎶",
            "🏴‍☠️","🚩","🔴","🟠","🟡","🟢","🔵","🟣",
            "⬛","🟥","🟧","🟨","🟩","🟦","🟪","⬜",
            "🔐","🔑","🗝️","🔒","🔓","🚪","🪤","🧱",
            "⚙️","🔧","🔨","🛠️","⚒️","🪚","🔩","🪛",
            "🌈","🌊","🏔️","🌋","🏜️","🌿","🍀","🌺",
            "🌸","🌼","🌻","🌹","🥀","🌷","🍁","🍂",
            "🦋","🐝","🪲","🐛","🦟","🦗","🦎","🦔",
            "🧠","👁️","👀","👣","🫀","🫁","🦷","🦴",
        ]
        def fn():
            words = text.split()
            random.shuffle(words)
            em = random.choice(EMO_SHUFFLE_POOL)
            return f"{em} {' '.join(words)} {em}"
        state.add_group_tasks(chat_id, "shuffle_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def rainbow_nc(chat_id: int, text: str):
        RAINBOW = ["🔴","🟠","🟡","🟢","🔵","🟣","⚪"]
        idx = [0]
        def fn():
            em = RAINBOW[idx[0] % len(RAINBOW)]
            idx[0] += 1
            return f"{em} {text} {em}"
        state.add_group_tasks(chat_id, "rainbow_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def mirror_nc(chat_id: int, text: str):
        flip = [False]
        def fn():
            t = text[::-1] if flip[0] else text
            flip[0] = not flip[0]
            return f"↔️ {t} ↔️"
        state.add_group_tasks(chat_id, "mirror_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def counter_nc(chat_id: int, text: str):
        count = [0]
        def fn():
            count[0] += 1
            return f"💀 {text} [{count[0]:04d}]"
        state.add_group_tasks(chat_id, "counter_nc", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def ncemo_nc(chat_id: int, text: str):
        NCEMO_COMBOS = [
            "🦦🍓", "😍🎀", "😆🎀", "🥷🏻🔥", "🐅💥",
            "♻️🥂", "🤣🍓", "😂🎀", "🤬❤️‍🩹", "🗿🩷",
            "🐧🎀", "🫶🏻🍓", "🖕🏻♻️", "🚌💥", "😍🥂",
            "🌎💧", "💢🩸", "💉🧌", "⋆‧°𓏲ּ𝄢🧸", "⋆˚꩜｡🩷",
            "♡🍓",
        ]
        def fn():
            combo = random.choice(NCEMO_COMBOS)
            tail  = combo * 20
            return f"{text} {tail}"
        state.add_group_tasks(chat_id, "ncemo_nc", NameChangeEngine._make_tasks(chat_id, fn))


# ==============================================================================
# NCLOCK ENGINE — TARGET BY @MENTION / REPLY / AUTO-SCAN
# ==============================================================================
# .nclock @username   → attack that specific bot
# .nclock <num_id>    → attack by numeric ID
# reply to enemy msg  → attack that user/bot
# .nclock alone       → auto-scan admin list for foreign bots and attack all
#
# Goal: flood the target bot's update queue so their script crashes/lags,
# AND dominate the group name so only our changes are visible.
# ==============================================================================

class NClockEngine:

    # ── attack coroutines — all defined at class level (no closure bug) ───────

    @staticmethod
    async def _api_flood(bot: Bot, chat_id: int, enemy: dict):
        while True:
            try:
                await bot.get_chat_member(chat_id, enemy["id"])
                await bot.send_chat_action(chat_id, action="typing")
                await asyncio.sleep(0)
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after) + 0.1)
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(Config.SLEEP_SLOW)

    @staticmethod
    async def _name_flood(bot: Bot, chat_id: int, enemy: dict):
        n   = enemy["name"]
        titles = [
            f"🎀 {n} 𝘔𝘈𝘈 𝘊𝘏𝘜𝘋 𝘎𝘠𝘐 𝘛𝘌𝘙𝘐 🎀",  f"🤬 {n} 𝘙𝘈𝘕𝘋𝘐𝘒𝘌 🤬",
            f"😅🍓 {n} 𝘒𝘈𝘔𝘡𝘖𝘙 𝘜𝘛𝘏 𝘔𝘋𝘊 😅🍓", f"🧸🫶🏻 {n} = 𝘛𝘌𝘙𝘐 𝘙𝘕𝘋𝘐 𝘔𝘈𝘈 𝘒𝘖 𝘔𝘈𝘈𝘙𝘜𝘕𝘎𝘈 🧸🫶🏻",
            f"🗿 {n} 𝘛𝘌𝘙𝘈 𝘉𝘈𝘈𝘗 𝘋𝘌𝘝 🗿",  f"👑 {n} 𝘒𝘈𝘔𝘡𝘖𝘙 𝘏𝘈𝘐 𝘈𝘉𝘏𝘐 𝘛𝘜 👑",
            f"😳🖕🏻 {n} = 𝘛𝘌𝘙𝘔𝘐𝘕𝘈𝘛𝘌𝘋 😳🖕🏻", f"🦦 𝘛𝘌𝘙𝘈 𝘉𝘈𝘈𝘗 𝘋𝘌𝘝 {n} 🦦",
            f"😆🎀 {n} 𝘔𝘈𝘋𝘈𝘙𝘊𝘏𝘖𝘋 😆🎀",  f"🩷 {n} 𝘛𝘌𝘙𝘐 𝘒𝘈𝘔𝘡𝘖𝘙 𝘚𝘊𝘙𝘐𝘗𝘛 𝘔𝘈𝘙 𝘎𝘠𝘐 🩷",
        ]
        idx = 0
        while True:
            try:
                title = titles[idx % len(titles)] + "\u200b" * (idx % 6)
                idx  += 1
                await bot.set_chat_title(chat_id=chat_id, title=title)
                state.total_name_changes += 1
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _desc_flood(bot: Bot, chat_id: int, enemy: dict):
        base = f"💀 {enemy['name']} TERMINATED BY V4 ULTIMATE 💀\n"
        ctr  = 0
        while True:
            try:
                desc = (base * 20)[:255] + " " * (ctr % 4)
                ctr += 1
                await bot.set_chat_description(chat_id=chat_id, description=desc)
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _mention_spam(bot: Bot, chat_id: int, enemy: dict):
        mention = f"@{enemy['username']}" if enemy.get("username") else enemy["name"]
        texts   = [
            f"😳 {mention} 𝘒𝘈𝘔𝘡𝘖𝘙 𝘚𝘊𝘙𝘐𝘗𝘛 𝘜𝘚𝘌𝘙😳",
            f"😍 {mention} 𝘔𝘈𝘈 𝘊𝘏𝘜𝘋 𝘎𝘠𝘐 𝘒𝘠𝘈 𝘛𝘌𝘙𝘐😍",
            f"♻️ {mention} Fᴜᴄᴋᴇᴅ Bʏ DʀᴀɢᴏN Bᴏᴛ♻️",
            f"🤣💔 {mention} KᴀᴍᴢᴏR Bᴏᴛ🤣💔",
            f"😆🔥 {mention} 𝘓𝘜𝘕𝘋 𝘗𝘈𝘒𝘈𝘋 𝘒𝘈𝘔𝘡𝘖𝘙 𝘉𝘖𝘛😆🔥",
            f"🗿🔥 {mention} 𝘈𝘉𝘌 𝘙𝘈𝘕𝘋𝘐𝘒𝘌 𝘉𝘈𝘊𝘊𝘏𝘌🗿🔥",
            f"☠️ {mention} = 𝘛𝘌𝘙𝘐 𝘔𝘈𝘈 𝘏𝘐 𝘊𝘏𝘜𝘋 𝘎𝘠𝘐😂🎀",
        ]
        idx = 0
        while True:
            try:
                await bot.send_message(chat_id=chat_id, text=texts[idx % len(texts)])
                idx += 1
                state.total_messages += 1
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _action_spam(bot: Bot, chat_id: int, enemy: dict):
        actions = ["typing","upload_photo","upload_video","upload_audio",
                   "upload_document","record_voice","record_video","find_location"]
        idx = 0
        while True:
            try:
                await bot.send_chat_action(chat_id=chat_id, action=actions[idx % len(actions)])
                idx += 1
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _admin_abuse(bot: Bot, chat_id: int, enemy: dict):
        while True:
            try:
                await bot.promote_chat_member(
                    chat_id=chat_id, user_id=enemy["id"],
                    can_change_info=False, can_delete_messages=False,
                    can_invite_users=False, can_restrict_members=False,
                    can_pin_messages=False, can_manage_chat=False,
                )
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _pin_loop(bot: Bot, chat_id: int, enemy: dict):
        while True:
            try:
                sent = await bot.send_message(
                    chat_id=chat_id,
                    text=f"🔥 ATTACKING {enemy['name']} — V4 DOMINANCE 🔥",
                )
                await bot.pin_chat_message(chat_id=chat_id, message_id=sent.message_id,
                                           disable_notification=True)
                await bot.unpin_chat_message(chat_id=chat_id, message_id=sent.message_id)
                state.total_messages += 1
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    @staticmethod
    async def _spam_flood(bot: Bot, chat_id: int, enemy: dict):
        while True:
            try:
                txt = random.choice(state.spam_msgs).replace("{target}", enemy["name"])
                await bot.send_message(chat_id=chat_id, text=txt)
                state.total_messages += 1
            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after))
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    # ── global rotating NC flood with full bypass ─────────────────────────────
    @staticmethod
    async def _global_nc(chat_id: int):
        all_bots  = state.all_bots()
        if not all_bots:
            return
        cooldowns: Dict[int, float] = {b.id: 0.0 for b in all_bots}
        dominance = [
            "😭 𝘍𝘜𝘊𝘒𝘌𝘋 𝘉𝘠 𝘋𝘙𝘈𝘎𝘖𝘕😭",
            "🌎 𝘛𝘌𝘙𝘌 𝘉𝘈𝘈𝘗 𝘹𝘋𝘳𝘢𝘨𝘰𝘯 🌎",
            " Cʜᴀʟ Rᴀɴᴅɪᴋᴇ😆👋🏻😆👋🏻😆👋🏻😆👋🏻😆👋🏻",
            "🔱 𝑇𝐸𝑅𝐴 𝐵𝐴𝐴𝑃 𝐷𝑅𝐴𝐺𝑂𝑁 𝐻 𝑀𝐷𝐶",
            "😁 Wᴇ'ʀᴇ Yᴏᴜʀ Dᴀᴅᴅʏ's 😁",
            "🗿 V4 Oᴡɴs Tɢ 🗿",
            "💢 Mᴀᴀ Cʜᴜᴅ Gʏɪ Kʏᴀ Tᴇʀᴇ Bᴏᴛs Kɪ💢",
            "🔥 Sᴀʟᴀᴍ Tʜᴏᴋ Mᴅᴄ 🔥",
        ]
        idx    = 0
        cursor = 0
        n      = len(all_bots)
        cand: Optional[Bot] = None
        while True:
            try:
                now  = time.monotonic()
                cand = None
                for _ in range(n):
                    c = all_bots[cursor % n]
                    cursor += 1
                    if cooldowns[c.id] <= now:
                        cand = c
                        break
                if cand is None:
                    await asyncio.sleep(max(0.001, min(cooldowns.values()) - now))
                    continue
                title = dominance[idx % len(dominance)] + "\u200b" * (idx % 6)
                idx  += 1
                await cand.set_chat_title(chat_id=chat_id, title=title)
                state.total_name_changes += 1
            except RetryAfter as exc:
                if cand:
                    cooldowns[cand.id] = time.monotonic() + float(exc.retry_after)
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(0)

    # ── main entry point ──────────────────────────────────────────────────────
    @staticmethod
    async def attack(update: Update, args: List[str]):
        chat_id  = update.effective_chat.id
        scan_msg = await update.message.reply_text("🔱 **NCLOCK SCANNING...**")

        try:
            my_ids: set = {b.id for b in state.all_bots()}
            enemies: List[dict] = []

            # ── Priority 1: @username or numeric ID in args ───────────────────
            for arg in args:
                arg = arg.strip()
                uname  = arg.lstrip("@").lower() if arg.startswith("@") else None
                num_id = None
                if not uname:
                    try:
                        num_id = int(arg)
                    except ValueError:
                        pass
                if uname or num_id:
                    try:
                        if uname:
                            cm = await state.leader_bot.get_chat_member(chat_id, f"@{uname}")
                        else:
                            cm = await state.leader_bot.get_chat_member(chat_id, num_id)
                        u = cm.user
                        if u.id not in my_ids:
                            enemies.append({
                                "id": u.id,
                                "name": u.first_name,
                                "username": u.username,
                                "full_name": u.full_name,
                            })
                            my_ids.add(u.id)
                    except Exception as exc:
                        Logger.warn(f"Could not fetch target {arg}: {exc}")

            # ── Priority 2: reply to enemy's message ──────────────────────────
            if not enemies and update.message.reply_to_message:
                u = update.message.reply_to_message.from_user
                if u and u.id not in my_ids:
                    enemies.append({
                        "id": u.id,
                        "name": u.first_name or "enemy",
                        "username": u.username,
                        "full_name": u.full_name,
                    })

            # ── Priority 3: auto-scan group admins for foreign bots ───────────
            if not enemies:
                try:
                    admins = await state.leader_bot.get_chat_administrators(chat_id)
                    for adm in admins:
                        u = adm.user
                        if u.is_bot and u.id not in my_ids:
                            enemies.append({
                                "id": u.id,
                                "name": u.first_name,
                                "username": u.username,
                                "full_name": u.full_name,
                            })
                            my_ids.add(u.id)
                except Exception as exc:
                    Logger.warn(f"Admin scan: {exc}")

            if not enemies:
                await scan_msg.edit_text(
                    "❌ **No target found!**\n\n"
                    "How to use nclock:\n"
                    f"• `{state.prefix}nclock @botusername` — mention the enemy bot\n"
                    f"• `{state.prefix}nclock <bot_id>` — numeric ID\n"
                    f"• Reply to enemy's message → `{state.prefix}nclock`\n"
                    f"• `{state.prefix}nclock` alone → auto-scans admin bots"
                )
                return

            state.enemy_bots[chat_id] = enemies

            await scan_msg.edit_text(
                f"⚔️ **{len(enemies)} 𝘛𝘈𝘙𝘎𝘌𝘛(S) 𝘓𝘖𝘊𝘒𝘌𝘋!**\n"
                f"💀 `{', '.join(e['name'] for e in enemies)}`\n"
                f"🔥 **𝘓𝘈𝘜𝘕𝘊𝘏𝘐𝘕𝘎 𝘈𝘓𝘓 𝘈𝘛𝘛𝘈𝘊𝘒 𝘝𝘌𝘊𝘛𝘖𝘙𝘚...**"
            )

            attack_bots  = state.worker_bots if state.worker_bots else [state.leader_bot]
            all_tasks: List[asyncio.Task] = []

            attack_methods = [
                NClockEngine._api_flood,
                NClockEngine._name_flood,
                NClockEngine._desc_flood,
                NClockEngine._mention_spam,
                NClockEngine._action_spam,
                NClockEngine._admin_abuse,
                NClockEngine._pin_loop,
                NClockEngine._spam_flood,
            ]

            for en in enemies:
                for bot in attack_bots:
                    for method in attack_methods:
                        all_tasks.append(asyncio.create_task(method(bot, chat_id, en)))

            # global name domination with full bypass
            all_tasks.append(asyncio.create_task(NClockEngine._global_nc(chat_id)))

            state.add_group_tasks(chat_id, "nclock", all_tasks)

            total_v = len(enemies) * len(attack_bots) * len(attack_methods)
            await update.message.reply_text(
                f"✅ **NCLOCK LAUNCHED!**\n\n"
                f"⚔️ **Targets:** {len(enemies)}\n"
                f"🤖 **Attack Bots:** {len(attack_bots)}\n"
                f"🔥 **Attack Vectors:** {total_v}\n"
                f"💀 **Attacking:** `{', '.join(e['name'] for e in enemies)}`\n\n"
                f"🔥 **𝘞𝘌 𝘖𝘞𝘕𝘚 𝘛𝘎!** 🔥\n\n"
                f"Use `{state.prefix}stopnclock` to stop."
            )

        except Exception as exc:
            Logger.error(f"NCLOCK error: {exc}")
            try:
                await scan_msg.edit_text(f"❌ NCLOCK error: {str(exc)[:150]}")
            except Exception:
                pass


# ==============================================================================
# RAID ENGINE
# ==============================================================================

class RaidEngine:

    @staticmethod
    async def reply_raid(update: Update, target: str):
        chat_id  = update.effective_chat.id
        seed_id: Optional[int] = (
            update.message.reply_to_message.message_id
            if update.message.reply_to_message else None
        )
        # Shared mutable ref — all bots + new-msg tracker write/read this
        reply_target: list = [seed_id]
        state.rr_reply_targets[chat_id] = reply_target

        async def raid_loop(bot: Bot):
            while True:
                try:
                    msg    = random.choice(state.rr_texts).replace("{target}", target)
                    kwargs = {"chat_id": chat_id, "text": msg}
                    cur    = reply_target[0]
                    if cur:
                        kwargs["reply_to_message_id"] = cur
                    sent = await bot.send_message(**kwargs)
                    state.total_messages += 1
                    # Always reply to our own last sent msg so bots chain-reply
                    reply_target[0] = sent.message_id
                    await asyncio.sleep(state.cmd_delay)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(raid_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "reply_raid", tasks)
        info = f"replying to msg #{seed_id}" if seed_id else "chain mode"
        await update.message.reply_text(f"🔥 **RR ON:** `{target}` ({info})")

    @staticmethod
    async def custom_reply_raid(update: Update, text: str):
        chat_id  = update.effective_chat.id
        seed_id: Optional[int] = (
            update.message.reply_to_message.message_id
            if update.message.reply_to_message else None
        )
        reply_target: list = [seed_id]
        state.crr_reply_targets[chat_id] = reply_target

        async def raid_loop(bot: Bot):
            while True:
                try:
                    kwargs = {"chat_id": chat_id, "text": text}
                    cur    = reply_target[0]
                    if cur:
                        kwargs["reply_to_message_id"] = cur
                    sent = await bot.send_message(**kwargs)
                    state.total_messages += 1
                    reply_target[0] = sent.message_id
                    await asyncio.sleep(state.cmd_delay)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(raid_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "custom_reply_raid", tasks)
        info = f"replying to msg #{seed_id}" if seed_id else "chain mode"
        await update.message.reply_text(f"💀 **CRR STARTED!** ({info})")

    @staticmethod
    async def spam(update: Update, target: str):
        chat_id = update.effective_chat.id

        async def spam_loop(bot: Bot):
            while True:
                try:
                    msg = random.choice(state.spam_msgs).replace("{target}", target)
                    await bot.send_message(chat_id=chat_id, text=msg)
                    state.total_messages += 1
                    await asyncio.sleep(state.cmd_delay)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(spam_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "spam", tasks)
        await update.message.reply_text(f"📨 **SPAM ON:** `{target}`")

    @staticmethod
    async def custom_spam(update: Update, text: str):
        chat_id = update.effective_chat.id

        async def spam_loop(bot: Bot):
            while True:
                try:
                    await bot.send_message(chat_id=chat_id, text=text)
                    state.total_messages += 1
                    await asyncio.sleep(state.cmd_delay)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(spam_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "custom_spam", tasks)
        await update.message.reply_text("📨 **CUSTOM SPAM STARTED!**")

    @staticmethod
    async def flood(update: Update, text: str):
        chat_id = update.effective_chat.id

        async def flood_loop(bot: Bot):
            while True:
                try:
                    await bot.send_message(chat_id=chat_id, text=text)
                    state.total_messages += 1
                    await asyncio.sleep(state.cmd_delay)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(flood_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "flood", tasks)
        await update.message.reply_text("🌊 **FLOOD STARTED!**")


# ==============================================================================
# MEDIA SPAM ENGINE
# ==============================================================================

class MediaSpamEngine:

    @staticmethod
    async def set_group_pfp(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message or not update.message.reply_to_message.photo:
            await update.message.reply_text("❌ Reply to a photo to set it as group PFP!")
            return
        msg = await update.message.reply_text("📸 Setting group profile picture...")
        try:
            photo = update.message.reply_to_message.photo[-1]
            file_obj = await photo.get_file()
            buf = io.BytesIO()
            await file_obj.download_to_memory(buf)
            buf.seek(0)
            await state.leader_bot.set_chat_photo(chat_id=chat_id, photo=buf)
            await msg.edit_text("✅ **Group PFP changed!**")
        except Exception as exc:
            await msg.edit_text(f"❌ PFP Error: {exc}")

    @staticmethod
    async def run(update: Update, media_type: str):
        chat_id = update.effective_chat.id

        if not update.message.reply_to_message:
            await update.message.reply_text(f"❌ Reply to a {media_type} message first!")
            return

        reply = update.message.reply_to_message
        media_id = None

        if media_type == "vn" and reply.voice:
            media_id = reply.voice.file_id
        elif media_type == "video" and reply.video:
            media_id = reply.video.file_id
        elif media_type == "sticker" and reply.sticker:
            media_id = reply.sticker.file_id
        elif media_type == "gif" and reply.animation:
            media_id = reply.animation.file_id

        if not media_id:
            await update.message.reply_text(
                f"❌ That message has no {media_type}. Reply to a {media_type} message!"
            )
            return

        async def media_loop(bot: Bot):
            while True:
                try:
                    if media_type == "pic":
                        await bot.send_photo(chat_id=chat_id, photo=media_id)
                    elif media_type == "vn":
                        await bot.send_voice(chat_id=chat_id, voice=media_id)
                    elif media_type == "video":
                        await bot.send_video(chat_id=chat_id, video=media_id)
                    elif media_type == "sticker":
                        await bot.send_sticker(chat_id=chat_id, sticker=media_id)
                    elif media_type == "gif":
                        await bot.send_animation(chat_id=chat_id, animation=media_id)
                    state.total_messages += 1
                    await asyncio.sleep(Config.SLEEP_NORMAL)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(media_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, f"media_{media_type}", tasks)
        await update.message.reply_text(f"🚀 **{media_type.upper()} SPAM STARTED!**")


# ==============================================================================
# DESCRIPTION ENGINE
# ==============================================================================

class DescriptionEngine:

    @staticmethod
    async def run(update: Update, text: str):
        chat_id = update.effective_chat.id

        # Announce what changed
        try:
            chat_obj = await state.leader_bot.get_chat(chat_id=chat_id)
            old_desc = (chat_obj.description or "").strip() or "(empty)"
        except Exception:
            old_desc = "(unknown)"
        await state.leader_bot.send_message(
            chat_id=chat_id,
            text=(f"📝 **DESCRIPTION CHANGED**\n\n"
                  f"🔴 *Before:* `{old_desc[:180]}`\n\n"
                  f"🟢 *After:* `{text[:180]}`"),
            parse_mode="Markdown",
        )

        async def desc_loop(bot: Bot):
            ctr = 0
            while True:
                try:
                    desc = (text + " " * (ctr % 5))[:255]
                    ctr += 1
                    await bot.set_chat_description(chat_id=chat_id, description=desc)
                    await asyncio.sleep(0.15)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(Config.SLEEP_SLOW)

        tasks = [asyncio.create_task(desc_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "description", tasks)
        await update.message.reply_text("🌀 **DESCRIPTION LOOP STARTED!**")


# ==============================================================================
# EXTRAS ENGINE  (TTS / SONG / YT / AILOGO / AUTOREACT)
# ==============================================================================

try:
    from gtts import gTTS as _gTTS
    HAS_GTTS = True
except ImportError:
    HAS_GTTS = False

try:
    from PIL import Image as _Image, ImageDraw as _ImageDraw, ImageFont as _ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import requests as _requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

try:
    import yt_dlp as _yt_dlp
    HAS_YTDLP = True
except ImportError:
    HAS_YTDLP = False


class ExtrasEngine:

    # ── TTS ──────────────────────────────────────────────────────────────────
    @staticmethod
    async def tts(update: Update, text: str):
        chat_id = update.effective_chat.id
        if not HAS_GTTS:
            await update.message.reply_text("❌ gTTS not installed (pip install gtts)"); return
        msg = await update.message.reply_text("🔊 Generating voice...")
        try:
            buf = io.BytesIO()
            tts = _gTTS(text=text, lang="hi")
            tts.write_to_fp(buf)
            buf.seek(0)
            buf.name = "tts.mp3"
            await state.leader_bot.send_voice(chat_id=chat_id, voice=buf, caption=f"🔊 {text[:60]}")
            await msg.delete()
        except Exception as exc:
            await msg.edit_text(f"❌ TTS Error: {exc}")

    # ── SONG (download audio via yt-dlp and send) ─────────────────────────────
    @staticmethod
    async def song(update: Update, query: str):
        chat_id = update.effective_chat.id
        if not HAS_YTDLP:
            await update.message.reply_text("❌ yt-dlp not installed (pip install yt-dlp)"); return
        msg = await update.message.reply_text("🎵 Searching & downloading...")
        info_holder: dict = {}
        tmp_path = None
        try:
            # Android client bypasses YouTube's bot-detection / sign-in wall
            ydl_opts = {
                "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
                "outtmpl": "/tmp/v4_song_%(id)s.%(ext)s",
                "quiet": True,
                "noplaylist": True,
                "default_search": "ytsearch1",
                "no_warnings": True,
                "extractor_args": {
                    "youtube": {
                        "player_client": ["android", "web"],
                    }
                },
                "http_headers": {
                    "User-Agent": (
                        "Mozilla/5.0 (Linux; Android 12; Pixel 6) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/112.0.0.0 Mobile Safari/537.36"
                    ),
                },
            }
            loop = asyncio.get_event_loop()

            def _download():
                with _yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(query, download=True)
                    if "entries" in info:
                        info = info["entries"][0]
                    info_holder["title"] = info.get("title", query)
                    info_holder["id"]    = info.get("id", "v4song")
                    info_holder["ext"]   = info.get("ext", "m4a")

            await loop.run_in_executor(None, _download)

            vid_id = info_holder["id"]
            ext    = info_holder["ext"]
            title  = info_holder["title"]
            # Locate the actual downloaded file (ext may differ from requested)
            import glob as _glob
            matches = _glob.glob(f"/tmp/v4_song_{vid_id}.*")
            if not matches:
                await msg.edit_text("❌ File not found after download"); return
            tmp_path = matches[0]

            await msg.edit_text(f"📤 Sending: **{title}**...")
            with open(tmp_path, "rb") as f:
                await state.leader_bot.send_audio(
                    chat_id=chat_id,
                    audio=f,
                    title=title[:60],
                    caption=f"🎵 {title[:100]}\n⛧ V4 ULTIMATE",
                )
            await msg.delete()
        except Exception as exc:
            await msg.edit_text(f"❌ Song Error: {exc}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try: os.remove(tmp_path)
                except: pass

    # ── YT SEARCH (top 10 list with pick) ────────────────────────────────────
    @staticmethod
    async def search_youtube(update: Update, query: str, label: str):
        chat_id = update.effective_chat.id
        if not HAS_REQUESTS:
            await update.message.reply_text("❌ requests not installed"); return
        msg = await update.message.reply_text(f"🔍 Searching top 10: {query}...")
        try:
            url     = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            resp    = _requests.get(url, headers=headers, timeout=12)
            # Extract up to 10 unique video IDs
            ids    = list(dict.fromkeys(re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', resp.text)))[:10]
            titles = re.findall(r'"title":\{"runs":\[\{"text":"([^"]+)"', resp.text)
            if not ids:
                await msg.edit_text("❌ No results found."); return
            results = []
            lines   = [f"🎬 **YT TOP {len(ids)} — {query}**\n━━━━━━━━━━━━━━━━━━"]
            for i, vid_id in enumerate(ids):
                title   = titles[i] if i < len(titles) else f"Video {i+1}"
                yt_url  = f"https://youtu.be/{vid_id}"
                results.append((title, yt_url, vid_id))
                lines.append(f"**{i+1}.** {title[:55]}\n    🔗 {yt_url}")
            lines.append(f"\n━━━━━━━━━━━━━━━━━━\n"
                         f"▶️ Use `.ytpick <number>` to get any video\n"
                         f"🎵 Use `.song {query}` to download audio")
            # Store results for ytpick
            state.yt_results[chat_id] = results
            await msg.edit_text("\n".join(lines), disable_web_page_preview=True)
        except Exception as exc:
            await msg.edit_text(f"❌ Search Error: {exc}")

    # ── AILOGO ───────────────────────────────────────────────────────────────
    @staticmethod
    async def ailogo(update: Update, text: str):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed (pip install Pillow)"); return
        msg = await update.message.reply_text("🎨 Generating logo...")
        try:
            W, H = 800, 300
            style = random.randint(0, 6)
            img  = _Image.new("RGB", (W, H))
            draw = _ImageDraw.Draw(img)

            if style == 0:
                for y in range(H):
                    r = int(10 + 20 * y / H)
                    draw.line([(0, y), (W, y)], fill=(r, 10, 30))
                for _ in range(200):
                    x, y = random.randint(0, W), random.randint(0, H)
                    r = random.randint(1, 4)
                    c = random.choice([(255,50,50),(50,255,200),(50,100,255),(255,215,0),(200,0,255),(0,255,255)])
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=c)
                text_color = (255, 215, 0)
                border_colors = [(255,0,150),(0,255,200),(100,0,255),(255,215,0)]

            elif style == 1:
                for y in range(H):
                    ratio = y / H
                    r_c = int(255)
                    g_c = int(120 * (1 - ratio))
                    draw.line([(0, y), (W, y)], fill=(r_c, g_c, 0))
                for _ in range(100):
                    x, y = random.randint(0, W), random.randint(0, H)
                    draw.ellipse([x-2, y-2, x+2, y+2], fill=(255, 255, random.randint(0, 80)))
                text_color = (255, 255, 255)
                border_colors = [(255,80,0),(255,160,0),(255,220,0),(255,255,100)]

            elif style == 2:
                img.paste((4, 4, 14), [0, 0, W, H])
                for _ in range(350):
                    x, y = random.randint(0, W), random.randint(0, H)
                    b = random.randint(140, 255)
                    r = random.randint(1, 2)
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=(b, b, b))
                for _ in range(4):
                    cx, cy = random.randint(100, W-100), random.randint(40, H-40)
                    nc = random.choice([(80,0,130),(0,50,140),(130,40,0),(0,100,100)])
                    for _ in range(400):
                        px = cx + random.randint(-70, 70)
                        py = cy + random.randint(-50, 50)
                        if 0 <= px < W and 0 <= py < H:
                            draw.point((px, py), fill=nc)
                text_color = (180, 230, 255)
                border_colors = [(0,100,200),(50,0,150),(0,200,255),(100,50,200)]

            elif style == 3:
                img.paste((0, 5, 0), [0, 0, W, H])
                for x in range(0, W, 25):
                    draw.line([(x, 0), (x, H)], fill=(0, 25, 0))
                for y in range(0, H, 25):
                    draw.line([(0, y), (W, y)], fill=(0, 25, 0))
                for _ in range(250):
                    x, y = random.randint(0, W), random.randint(0, H)
                    g = random.randint(80, 255)
                    draw.point((x, y), fill=(0, g, 0))
                text_color = (0, 255, 80)
                border_colors = [(0,200,0),(0,255,80),(50,255,50),(0,180,0)]

            elif style == 4:
                for x in range(W):
                    ratio = x / W
                    r_c = int(120 + 80 * ratio)
                    g_c = int(0 + 20 * ratio)
                    b_c = int(200 - 80 * ratio)
                    draw.line([(x, 0), (x, H)], fill=(r_c, g_c, b_c))
                for _ in range(120):
                    x, y = random.randint(0, W), random.randint(0, H)
                    r = random.randint(2, 6)
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=(255, 180, 255))
                text_color = (255, 255, 255)
                border_colors = [(220,0,200),(180,0,255),(255,100,220),(100,0,200)]

            elif style == 5:
                for y in range(H):
                    ratio = y / H
                    r_c = int(5 + 50 * ratio)
                    g_c = int(5 + 35 * ratio)
                    draw.line([(0, y), (W, y)], fill=(r_c, g_c, 0))
                for _ in range(80):
                    x, y = random.randint(0, W), random.randint(0, H)
                    r = random.randint(1, 5)
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=(255, 215, 0))
                text_color = (255, 215, 0)
                border_colors = [(180,130,0),(255,215,0),(200,160,0),(255,240,100)]

            else:
                for y in range(H):
                    ratio = y / H
                    g_c = int(80 + 80 * ratio)
                    draw.line([(0, y), (W, y)], fill=(0, g_c, 200))
                for x in range(0, W, 40):
                    draw.line([(x, 0), (x, H)], fill=(0, 255, 255))
                for _ in range(60):
                    x, y = random.randint(0, W), random.randint(0, H)
                    r = random.randint(1, 4)
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=(0, 255, 255))
                text_color = (0, 255, 255)
                border_colors = [(0,200,255),(0,255,200),(50,150,255),(0,255,255)]

            for i, bc in enumerate(border_colors):
                draw.rectangle([i, i, W-1-i, H-1-i], outline=bc)

            safe = text[:20]
            font_size = max(20, min(80, 600 // max(len(safe), 1)))
            try:
                font  = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
                sfont = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
            except Exception:
                font  = _ImageFont.load_default()
                sfont = font

            bbox = draw.textbbox((0, 0), safe, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            tx, ty = (W - tw) // 2, (H - th) // 2 - 15

            for ox, oy in [(-2,0),(2,0),(0,-2),(0,2),(-2,-2),(2,2),(-2,2),(2,-2)]:
                draw.text((tx+ox, ty+oy), safe, font=font, fill=(0,0,0))
            draw.text((tx, ty), safe, font=font, fill=text_color)

            sub = "⛧ V4 ULTIMATE ⛧"
            sb  = draw.textbbox((0, 0), sub, font=sfont)
            draw.text(((W - (sb[2]-sb[0]))//2, ty + th + 12), sub, font=sfont, fill=text_color)

            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            buf.name = "logo.png"
            await state.leader_bot.send_photo(chat_id=chat_id, photo=buf, caption=f"🎨 **{text}** | V4 Logo")
            await msg.delete()
        except Exception as exc:
            await msg.edit_text(f"❌ Logo Error: {exc}")


# ==============================================================================
# AUTOREACT HANDLER  (fires on every group message if enabled for that chat)
# ==============================================================================

async def autoreact_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    chat_id = update.effective_chat.id
    user    = update.effective_user

    # ══ RR / CRR new-message tracking — update reply target for any new msg ══
    _msg_id = update.message.message_id
    if chat_id in state.rr_reply_targets:
        state.rr_reply_targets[chat_id][0] = _msg_id
    if chat_id in state.crr_reply_targets:
        state.crr_reply_targets[chat_id][0] = _msg_id

    # ══ CAPTCHA CHECK ══ highest priority, runs before everything else ══════
    # Extract digits only so "46.", "46 ", " 46", "=46" all match correctly.
    if user and update.message.text:
        _cap_entry = state.pending_captchas.get(chat_id, {}).get(user.id)
        if _cap_entry:
            import re as _re
            _digits = _re.sub(r'\D', '', update.message.text.strip())
            if _digits and int(_digits) == int(_cap_entry["answer"]):
                # Correct — clear captcha immediately (before any await to avoid race)
                state.pending_captchas[chat_id].pop(user.id, None)
                try:
                    await state.leader_bot.delete_message(
                        chat_id=chat_id, message_id=_cap_entry["msg_id"]
                    )
                except Exception:
                    pass
                try:
                    _welcome_lines = [
                        f"🎉✅ [{user.first_name}](tg://user?id={user.id}) **𝗣𝗔𝗦𝗦𝗘𝗗 𝗩𝗘𝗥𝗜𝗙𝗜𝗖𝗔𝗧𝗜𝗢𝗡**\n\n🔓 𝗡𝗢𝗪 𝗬𝗢𝗨 𝗖𝗔𝗡 𝗧𝗔𝗟𝗞 𝗙𝗥𝗘𝗘𝗟𝗬\n🔥 𝗪𝗘𝗟𝗖𝗢𝗠 𝗧𝗢 𝗞𝗘𝗡𝗚𝗦 𝗘𝗥𝗔 🔥\n\n━━━━━━━━━━━━━━━━━━\n⚡ **V4 ULTIMATE** — *Security Active* ⚡",
                        f"💚✅ **Verification Complete!**\n\n👑 [{user.first_name}](tg://user?id={user.id}) — tum verified ho gaye!\n\n🎊 Ab tum group ka hissa ho — enjoy karo!\n🚀 V4 ne tumhara swagat kiya!\n\n━━━━━━━━━━━━━━━━━━\n🛡️ *Group protected by V4 ULTIMATE* 🛡️",
                        f"⚡🔓 **𝗖𝗔𝗣𝗧𝗖𝗛𝗔 𝗖𝗟𝗘𝗔𝗥𝗘𝗗!**\n\n🌟 [{user.first_name}](tg://user?id={user.id}) — 𝗣𝗔𝗦𝗦𝗘𝗗 𝗩𝗘𝗥𝗜𝗙𝗜𝗖𝗔𝗧𝗜𝗢𝗡!\n\n✨ 𝗬𝗢𝗨 𝗔𝗥𝗘 𝗡𝗢𝗪 𝗢𝗙𝗙𝗜𝗖𝗜𝗔𝗟 𝗠𝗘𝗠𝗕𝗘𝗥!\n💎 𝗪𝗘𝗟𝗖𝗢𝗠𝗘!\n\n━━━━━━━━━━━━━━━━━━\n🔥 *𝗣𝗢𝗪𝗘𝗥𝗘𝗗 𝗕𝗬 𝗩4* 🔥",
                    ]
                    import random as _rnd
                    await state.leader_bot.send_message(
                        chat_id=chat_id,
                        text=_rnd.choice(_welcome_lines),
                        parse_mode="Markdown",
                    )
                except Exception:
                    pass
                return   # stop — don't process this message further
    # ════════════════════════════════════════════════════════════════════════

    if user and not user.is_bot:
        state.seen_users.setdefault(chat_id, set()).add(user.id)
        state.msg_counts.setdefault(chat_id, {})
        state.msg_counts[chat_id][user.id] = state.msg_counts[chat_id].get(user.id, 0) + 1

    # AFK auto-reply — if owner is AFK and someone mentions/replies to them
    if (state.afk_msg is not None
            and user and user.id != state.owner_id
            and update.message.text):
        msg_txt = update.message.text
        owner_mentioned = (
            update.message.reply_to_message is not None
            and update.message.reply_to_message.from_user is not None
            and update.message.reply_to_message.from_user.id == state.owner_id
        )
        if owner_mentioned:
            try:
                await update.message.reply_text(
                    f"😴 **Owner AFK hai!**\n\n"
                    f"💬 Message: _{state.afk_msg}_\n\n"
                    f"🔔 Baad mein reply karega!",
                    parse_mode="Markdown"
                )
            except Exception:
                pass

    # Mirror relay — forward text to dest chat
    if update.message.text and chat_id in state.mirror_relays:
        try:
            sender = user.full_name if user else "?"
            await state.leader_bot.send_message(
                chat_id=state.mirror_relays[chat_id],
                text=f"🔁 [{sender}]: {update.message.text[:3000]}"
            )
        except Exception:
            pass

    # New member handling — antibot + welcome
    if update.message.new_chat_members:
        for member in update.message.new_chat_members:
            if member.is_bot and chat_id in state.antibot_chats:
                async def _ab(m=member):
                    for bot in state.all_bots():
                        try:
                            await bot.send_message(
                                chat_id=chat_id,
                                text=(f"🤖 ENEMY BOT DETECTED: [{m.first_name}](tg://user?id={m.id})\n"
                                      f"💬𝗩4 𝗔𝗡𝗧𝗜 𝗕𝗢𝗧 𝗣𝗥𝗢𝗧𝗢𝗖𝗢𝗟 𝗔𝗖𝗧𝗜𝗩𝗔𝗧𝗘𝗗"),
                                parse_mode="Markdown",
                            )
                        except Exception:
                            pass
                asyncio.create_task(_ab())
            if not member.is_bot and chat_id in state.welcome_msgs:
                try:
                    txt = state.welcome_msgs[chat_id].replace("{name}", member.first_name)
                    await state.leader_bot.send_message(chat_id=chat_id, text=txt)
                except Exception:
                    pass
            # ── CAPTCHA — math challenge for every new member ─────────────────
            if not member.is_bot and chat_id in state.captcha_chats:
                op = random.choice(["+", "-", "×"])
                if op == "+":
                    a, b = random.randint(2, 30), random.randint(2, 30)
                    answer = str(a + b)
                    expr = f"{a} + {b}"
                elif op == "-":
                    a, b = random.randint(2, 30), random.randint(2, 30)
                    if a < b: a, b = b, a
                    answer = str(a - b)
                    expr = f"{a} - {b}"
                else:
                    a, b = random.randint(2, 12), random.randint(2, 9)
                    answer = str(a * b)
                    expr = f"{a} × {b}"
                try:
                    cmsg = await state.leader_bot.send_message(
                        chat_id=chat_id,
                        text=(f"🔐 **VERIFICATION REQUIRED**\n\n"
                              f"👋 Hey [{member.first_name}](tg://user?id={member.id}), welcome!\n\n"
                              f"🧮 Solve this to prove you're human:\n"
                              f"➤ **{expr} = ?**\n\n"
                              f"💬 Just type the answer in the chat!\n"
                              f"⏳ You have **60 seconds** or you'll be auto-kicked!"),
                        parse_mode="Markdown",
                    )
                    state.pending_captchas.setdefault(chat_id, {})[member.id] = {
                        "answer": answer,
                        "msg_id": cmsg.message_id,
                        "name":   member.first_name,
                    }

                    async def _captcha_timer(uid=member.id, mid=cmsg.message_id, nm=member.first_name):
                        await asyncio.sleep(60)
                        pending = state.pending_captchas.get(chat_id, {})
                        if uid in pending:
                            del pending[uid]
                            try:
                                await state.leader_bot.ban_chat_member(
                                    chat_id=chat_id, user_id=uid
                                )
                                await asyncio.sleep(1)
                                await state.leader_bot.unban_chat_member(
                                    chat_id=chat_id, user_id=uid
                                )
                                await state.leader_bot.edit_message_text(
                                    chat_id=chat_id, message_id=mid,
                                    text=f"⏰ **{nm}** failed captcha and was kicked!"
                                )
                            except Exception:
                                pass

                    asyncio.create_task(_captcha_timer())
                except Exception:
                    pass

    # ── Track known chats ──────────────────────────────────────────────────────
    state.known_chats.add(chat_id)

    # ── Snipe cache (store for .snipe + editsnipper) ────────────────────────
    if update.message.text and user:
        cache = state.snipe_cache.setdefault(chat_id, {})
        cache[update.message.message_id] = (
            user.full_name, update.message.text, datetime.now().strftime("%H:%M:%S")
        )
        if len(cache) > 60:
            del cache[next(iter(cache))]

    # ── Trivia answer check ────────────────────────────────────────────────────
    if update.message.text and user and chat_id in state.trivia_active:
        q_data = state.trivia_active.get(chat_id)
        if q_data and update.message.text.strip().lower() == q_data["answer"].lower():
            del state.trivia_active[chat_id]
            state.trivia_scores.setdefault(chat_id, {})
            state.trivia_scores[chat_id][user.id] = state.trivia_scores[chat_id].get(user.id, 0) + 1
            pts = state.trivia_scores[chat_id][user.id]
            try:
                await state.leader_bot.send_message(
                    chat_id=chat_id,
                    text=f"🎉 **{user.first_name}** got it right! ⭐ Score: {pts}"
                )
            except Exception:
                pass

    # ── Auto-reply rules ───────────────────────────────────────────────────────
    if update.message.text and state.autoreply_rules.get(chat_id):
        low = update.message.text.lower()
        for trigger, response in list(state.autoreply_rules[chat_id].items()):
            if trigger.lower() in low:
                try:
                    await state.leader_bot.send_message(chat_id=chat_id, text=response)
                except Exception:
                    pass
                break

    # ── Shadowban — silently delete every message from banned users ────────────
    if user and state.shadowbanned.get(chat_id) and user.id in state.shadowbanned[chat_id]:
        try:
            await state.leader_bot.delete_message(
                chat_id=chat_id, message_id=update.message.message_id
            )
        except Exception:
            pass
        return

    # ── Spamshield — delete messages with blocked words ────────────────────────
    if update.message.text and state.spamshield_words.get(chat_id):
        low = update.message.text.lower()
        for word in state.spamshield_words[chat_id]:
            if word in low:
                try:
                    await state.leader_bot.delete_message(
                        chat_id=chat_id, message_id=update.message.message_id
                    )
                except Exception:
                    pass
                break

    # ── Echo flood ─────────────────────────────────────────────────────────────
    if update.message.text and chat_id in state.echo_chats:
        if not user or user.id not in state.admins:
            try:
                await state.leader_bot.send_message(chat_id=chat_id, text=update.message.text)
            except Exception:
                pass

    # ── Quote flood ────────────────────────────────────────────────────────────
    if update.message.text and chat_id in state.quoteflood_chats:
        if not user or user.id not in state.admins:
            author = user.first_name if user else "?"
            qtxt   = update.message.text[:80]
            async def _qfl():
                for qbot in state.all_bots():
                    try:
                        await qbot.send_message(chat_id=chat_id, text=f'💬 "{qtxt}"\n— {author}')
                        await asyncio.sleep(0.1)
                    except Exception:
                        pass
            asyncio.create_task(_qfl())

    # ── Reaction spam ──────────────────────────────────────────────────────────
    if chat_id in state.reaction_spam_chats:
        _rmid = update.message.message_id
        REACTS = ["😈", "🔥", "💀", "⚡", "🤡", "☠️", "👁", "💩", "🗿", "🤬"]
        async def _rsp():
            try:
                from telegram import ReactionTypeEmoji as _RTE
                for rbot in state.all_bots():
                    try:
                        await rbot.set_message_reaction(
                            chat_id=chat_id, message_id=_rmid,
                            reaction=[_RTE(emoji=random.choice(REACTS))]
                        )
                    except Exception:
                        pass
            except ImportError:
                pass
        asyncio.create_task(_rsp())

    # ── Watch keywords ─────────────────────────────────────────────────────────
    if update.message.text and state.watch_keywords.get(chat_id):
        low = update.message.text.lower()
        for kw, admin_id in list(state.watch_keywords[chat_id].items()):
            if kw.lower() in low:
                try:
                    sender = user.full_name if user else "?"
                    await state.leader_bot.send_message(
                        chat_id=admin_id,
                        text=(f"👁 **KEYWORD ALERT**\n\n"
                              f"📍 Chat: `{chat_id}`\n"
                              f"👤 {sender}\n"
                              f"🔑 Keyword: `{kw}`\n"
                              f"💬 {update.message.text[:200]}")
                    )
                except Exception:
                    pass

    # ── Original autoreact ─────────────────────────────────────────────────────
    emoji = state.autoreact_chats.get(chat_id)
    if not emoji:
        return
    mid = update.message.message_id
    try:
        from telegram import ReactionTypeEmoji
        await state.leader_bot.set_message_reaction(
            chat_id=chat_id,
            message_id=mid,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
        )
    except Exception:
        pass


async def edit_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Capture edited messages for .editsnipper."""
    if not update.edited_message:
        return
    msg     = update.edited_message
    chat_id = msg.chat_id
    if chat_id not in state.editsnipe_chats:
        return
    user     = msg.from_user
    new_text = msg.text or msg.caption or "—"
    # Look up original from snipe cache
    cache    = state.snipe_cache.get(chat_id, {})
    entry    = cache.get(msg.message_id)
    old_text = entry[1] if entry else "*(original not cached)*"
    try:
        await state.leader_bot.send_message(
            chat_id=chat_id,
            text=(f"✏️ **EDIT SNIPER FIRED** ✏️\n"
                  f"👤 {user.full_name if user else '?'}\n\n"
                  f"🔴 **Before:** {old_text[:250]}\n\n"
                  f"🟢 **After:** {new_text[:250]}"),
            parse_mode="Markdown",
        )
    except Exception:
        pass


# ==============================================================================
# UTILITIES
# ==============================================================================

class Utils:
    @staticmethod
    async def get_uptime() -> str:
        delta = datetime.now() - state.start_time
        days  = delta.days
        h, r  = divmod(delta.seconds, 3600)
        m, s  = divmod(r, 60)
        return f"{days}d {h}h {m}m {s}s" if days > 0 else f"{h}h {m}m {s}s"

    @staticmethod
    async def get_sys_stats() -> str:
        if not HAS_PSUTIL:
            return "📊 psutil not installed (pip install psutil)"
        cpu  = psutil.cpu_percent(interval=0.3)
        ram  = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/")
        return f"🖥️ CPU: {cpu}%\n💾 RAM: {ram}%\n💽 DISK: {disk.percent}%"


# ==============================================================================
# HEARTBEAT
# ==============================================================================

async def heartbeat_monitor():
    while True:
        await asyncio.sleep(Config.HEARTBEAT_INTERVAL)
        Logger.heartbeat()
        stats = state.get_stats()
        Logger.info(
            f"Workers={stats['workers']}  ActiveRaids={stats['active_raids']}"
            f"  Msgs={stats['total_msgs']}  NC={stats['total_nc']}"
        )


# ==============================================================================
# COMMAND HANDLER
# ==============================================================================

async def handle_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text    = update.message.text.strip()
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if user_id != state.owner_id and user_id not in state.admins:
        return

    parts   = text.split()
    cmd_raw = parts[0].lower()
    args    = parts[1:] if len(parts) > 1 else []

    if not cmd_raw.startswith(state.prefix):
        return
    cmd = cmd_raw[len(state.prefix):]

    Logger.info(f"CMD={cmd} user={user_id} chat={chat_id}")

    # ── NAME CHANGE COMMANDS ─────────────────────────────────────────────────

    if cmd == "hypernc":
        if not args:
            await update.message.reply_text("Usage: .hypernc <text>"); return
        await NameChangeEngine.hyper_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🚀 **HYPER NC STARTED:** `{' '.join(args)}`")

    elif cmd == "timenc":
        if not args:
            await update.message.reply_text("Usage: .timenc <text>"); return
        await NameChangeEngine.time_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"⏰ **TIME NC STARTED:** `{' '.join(args)}`")

    elif cmd == "glitchnc":
        if not args:
            await update.message.reply_text("Usage: .glitchnc <text>"); return
        await NameChangeEngine.glitch_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"⚡ **GLITCH NC STARTED:** `{' '.join(args)}`")

    elif cmd == "emonc":
        if not args:
            await update.message.reply_text("Usage: .emonc <text>"); return
        await NameChangeEngine.emoji_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"😎 **EMOJI NC STARTED:** `{' '.join(args)}`")

    elif cmd == "tigernc":
        if not args:
            await update.message.reply_text("Usage: .tigernc <text>"); return
        await NameChangeEngine.tiger_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🐅 **TIGER NC STARTED:** `{' '.join(args)}`")

    elif cmd == "flagnc":
        if not args:
            await update.message.reply_text("Usage: .flagnc <text>"); return
        await NameChangeEngine.flag_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🏁 **FLAG NC STARTED:** `{' '.join(args)}`")

    elif cmd == "ctmnc":
        if not args:
            await update.message.reply_text("Usage: .ctmnc <text>"); return
        await NameChangeEngine.custom_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"✨ **CUSTOM NC STARTED:** `{' '.join(args)}`")

    elif cmd == "emoshufflenc":
        if not args:
            await update.message.reply_text("Usage: .emoshufflenc <text>"); return
        await NameChangeEngine.shuffle_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🌀 **EMO SHUFFLE NC STARTED:** `{' '.join(args)}`")

    elif cmd == "rainbownc":
        if not args:
            await update.message.reply_text("Usage: .rainbownc <text>"); return
        await NameChangeEngine.rainbow_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🌈 **RAINBOW NC STARTED:** `{' '.join(args)}`")

    elif cmd == "mirrornc":
        if not args:
            await update.message.reply_text("Usage: .mirrornc <text>"); return
        await NameChangeEngine.mirror_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"↔️ **MIRROR NC STARTED:** `{' '.join(args)}`")

    elif cmd == "counternc":
        if not args:
            await update.message.reply_text("Usage: .counternc <text>"); return
        await NameChangeEngine.counter_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🔢 **COUNTER NC STARTED:** `{' '.join(args)}`")

    elif cmd == "ncemo":
        if not args:
            await update.message.reply_text("Usage: .ncemo <text>"); return
        await NameChangeEngine.ncemo_nc(chat_id, " ".join(args))
        await update.message.reply_text(f"🎭 **NCEMO STARTED:** `{' '.join(args)}`")

    # ── STOP NC COMMANDS ─────────────────────────────────────────────────────

    elif cmd == "stophypernc":
        ok = state.stop_group_tasks(chat_id, "hyper_nc")
        await update.message.reply_text("🛑 HYPER NC STOPPED" if ok else "❌ No active hyper NC")

    elif cmd == "stoptimenc":
        ok = state.stop_group_tasks(chat_id, "time_nc")
        await update.message.reply_text("🛑 TIME NC STOPPED" if ok else "❌ No active time NC")

    elif cmd == "stopglitchnc":
        ok = state.stop_group_tasks(chat_id, "glitch_nc")
        await update.message.reply_text("🛑 GLITCH NC STOPPED" if ok else "❌ No active glitch NC")

    elif cmd == "stopemonc":
        ok = state.stop_group_tasks(chat_id, "emoji_nc")
        await update.message.reply_text("🛑 EMOJI NC STOPPED" if ok else "❌ No active emoji NC")

    elif cmd == "stoptigernc":
        ok = state.stop_group_tasks(chat_id, "tiger_nc")
        await update.message.reply_text("🛑 TIGER NC STOPPED" if ok else "❌ No active tiger NC")

    elif cmd == "stopflagnc":
        ok = state.stop_group_tasks(chat_id, "flag_nc")
        await update.message.reply_text("🛑 FLAG NC STOPPED" if ok else "❌ No active flag NC")

    elif cmd == "stopctmnc":
        ok = state.stop_group_tasks(chat_id, "custom_nc")
        await update.message.reply_text("🛑 CUSTOM NC STOPPED" if ok else "❌ No active custom NC")

    elif cmd == "stopemoshufflenc":
        ok = state.stop_group_tasks(chat_id, "shuffle_nc")
        await update.message.reply_text("🛑 EMO SHUFFLE NC STOPPED" if ok else "❌ No active shuffle NC")

    elif cmd == "stoprainbownc":
        ok = state.stop_group_tasks(chat_id, "rainbow_nc")
        await update.message.reply_text("🛑 RAINBOW NC STOPPED" if ok else "❌ No active rainbow NC")

    elif cmd == "stopmirrornc":
        ok = state.stop_group_tasks(chat_id, "mirror_nc")
        await update.message.reply_text("🛑 MIRROR NC STOPPED" if ok else "❌ No active mirror NC")

    elif cmd == "stopcounternc":
        ok = state.stop_group_tasks(chat_id, "counter_nc")
        await update.message.reply_text("🛑 COUNTER NC STOPPED" if ok else "❌ No active counter NC")

    elif cmd == "stopncemo":
        ok = state.stop_group_tasks(chat_id, "ncemo_nc")
        await update.message.reply_text("🛑 NCEMO STOPPED" if ok else "❌ No active ncemo")

    # ── NCLOCK ───────────────────────────────────────────────────────────────

    elif cmd == "nclock":
        await NClockEngine.attack(update, args)

    elif cmd == "stopnclock":
        ok = state.stop_group_tasks(chat_id, "nclock")
        await update.message.reply_text("🛑 NCLOCK STOPPED" if ok else "❌ No active nclock")

    # ── RAID / SPAM COMMANDS ─────────────────────────────────────────────────

    elif cmd == "rr":
        if not args:
            await update.message.reply_text("Usage: .rr <target>"); return
        await RaidEngine.reply_raid(update, " ".join(args))

    elif cmd == "crr":
        if not args:
            await update.message.reply_text("Usage: .crr <text>"); return
        await RaidEngine.custom_reply_raid(update, " ".join(args))

    elif cmd == "spam":
        if not args:
            await update.message.reply_text("Usage: .spam <target>"); return
        await RaidEngine.spam(update, " ".join(args))

    elif cmd == "ctmspam":
        if not args:
            await update.message.reply_text("Usage: .ctmspam <text>"); return
        await RaidEngine.custom_spam(update, " ".join(args))

    elif cmd == "flood":
        if not args:
            await update.message.reply_text("Usage: .flood <text>"); return
        await RaidEngine.flood(update, " ".join(args))

    # ── STOP RAID/SPAM ───────────────────────────────────────────────────────

    elif cmd == "stoprr":
        ok = state.stop_group_tasks(chat_id, "reply_raid")
        state.rr_reply_targets.pop(chat_id, None)
        await update.message.reply_text("🛑 RR STOPPED" if ok else "❌ No active RR")

    elif cmd == "stopcrr":
        ok = state.stop_group_tasks(chat_id, "custom_reply_raid")
        state.crr_reply_targets.pop(chat_id, None)
        await update.message.reply_text("🛑 CRR STOPPED" if ok else "❌ No active CRR")

    elif cmd == "stopspam":
        ok = state.stop_group_tasks(chat_id, "spam")
        await update.message.reply_text("🛑 SPAM STOPPED" if ok else "❌ No active spam")

    elif cmd == "stopctmspam":
        ok = state.stop_group_tasks(chat_id, "custom_spam")
        await update.message.reply_text("🛑 CUSTOM SPAM STOPPED" if ok else "❌ No active custom spam")

    elif cmd == "stopflood":
        ok = state.stop_group_tasks(chat_id, "flood")
        await update.message.reply_text("🛑 FLOOD STOPPED" if ok else "❌ No active flood")

    elif cmd == "stopall":
        state.stop_all_tasks()
        await update.message.reply_text("☢️ **ALL TASKS STOPPED!**")

    elif cmd == "switch":
        # .switch <seconds>  — per-bot NC delay after each success
        if not args:
            await update.message.reply_text(
                f"⚡ **NC SWITCH DELAY**\n\n"
                f"Current: `{state.nc_switch_delay}s` per bot\n\n"
                f"Usage: `{state.prefix}switch <seconds>`\n"
                f"• `{state.prefix}switch 0`      — max speed (Telegram gates)\n"
                f"• `{state.prefix}switch 0.5`    — 0.5 s between each bot's NC\n"
                f"• `{state.prefix}switch 1`      — 1 s per bot (slower, stable)\n\n"
                f"With {len(state.all_bots())} bots @ 0s delay → ~1 NC per "
                f"{round(6/max(1,len(state.all_bots())),2)}s max gap"
            )
            return
        try:
            val = float(args[0])
            val = max(0.0, min(val, 60.0))
            state.nc_switch_delay = val
            await update.message.reply_text(
                f"⚡ **NC SWITCH DELAY SET:** `{val}s` per bot\n\n"
                f"With {len(state.all_bots())} bots, max NC gap ≈ "
                f"`{round(max(6.0, val * len(state.all_bots())), 2)}s`\n"
                f"_(applies to all running NC tasks immediately)_"
            )
        except ValueError:
            await update.message.reply_text(f"❌ Invalid number. Usage: `{state.prefix}switch 0.5`")

    elif cmd == "setdelay":
        # .setdelay <seconds>  — global inter-message delay in spam/flood/rr
        if not args:
            await update.message.reply_text(
                f"⏱ **COMMAND DELAY**\n\n"
                f"Current: `{state.cmd_delay}s` between messages\n\n"
                f"Usage: `{state.prefix}setdelay <seconds>`\n"
                f"• `{state.prefix}setdelay 0`      — absolute max speed\n"
                f"• `{state.prefix}setdelay 0.01`   — 10ms gap (default fast)\n"
                f"• `{state.prefix}setdelay 0.5`    — 0.5 s between messages\n"
                f"• `{state.prefix}setdelay 1`      — 1 s between messages"
            )
            return
        try:
            val = float(args[0])
            val = max(0.0, min(val, 60.0))
            state.cmd_delay = val
            await update.message.reply_text(
                f"⏱ **DELAY SET:** `{val}s` between every spam/flood/rr message\n"
                f"_(applies immediately to all running loops)_"
            )
        except ValueError:
            await update.message.reply_text(f"❌ Invalid number. Usage: `{state.prefix}setdelay 0.5`")

    # ── MEDIA SPAM COMMANDS ───────────────────────────────────────────────────

    elif cmd == "pic":
        await MediaSpamEngine.set_group_pfp(update)

    elif cmd == "vnspam":
        await MediaSpamEngine.run(update, "vn")

    elif cmd == "vidspam":
        await MediaSpamEngine.run(update, "video")

    elif cmd == "stickerspam":
        await MediaSpamEngine.run(update, "sticker")

    elif cmd == "gifspam":
        await MediaSpamEngine.run(update, "gif")

    elif cmd == "stoppic":
        ok = state.stop_group_tasks(chat_id, "media_pic")
        await update.message.reply_text("🛑 PIC SPAM STOPPED" if ok else "❌ No active pic spam")

    elif cmd == "stopvnspam":
        ok = state.stop_group_tasks(chat_id, "media_vn")
        await update.message.reply_text("🛑 VN SPAM STOPPED" if ok else "❌ No active vn spam")

    elif cmd == "stopvidspam":
        ok = state.stop_group_tasks(chat_id, "media_video")
        await update.message.reply_text("🛑 VIDEO SPAM STOPPED" if ok else "❌ No active video spam")

    elif cmd == "stopstickerspam":
        ok = state.stop_group_tasks(chat_id, "media_sticker")
        await update.message.reply_text("🛑 STICKER SPAM STOPPED" if ok else "❌ No active sticker spam")

    elif cmd == "stopgifspam":
        ok = state.stop_group_tasks(chat_id, "media_gif")
        await update.message.reply_text("🛑 GIF SPAM STOPPED" if ok else "❌ No active gif spam")

    # ── DESCRIPTION LOOP ──────────────────────────────────────────────────────

    elif cmd == "description":
        if not args:
            await update.message.reply_text("Usage: .description <text>"); return
        await DescriptionEngine.run(update, " ".join(args))

    elif cmd == "stopdescription":
        ok = state.stop_group_tasks(chat_id, "description")
        await update.message.reply_text("🛑 DESCRIPTION LOOP STOPPED" if ok else "❌ No active description loop")

    # ── BOT SWARM ─────────────────────────────────────────────────────────────

    elif cmd == "leftbots":
        await update.message.reply_text("👋 **Swarm leaving the chat...**")
        left = 0
        for bot in state.all_bots():
            try:
                await bot.leave_chat(chat_id=chat_id)
                left += 1
            except Exception:
                continue
        await update.message.reply_text(f"✅ {left} bot(s) left the chat.")

    # ── ADMIN COMMANDS ───────────────────────────────────────────────────────

    elif cmd == "subadmin":
        if update.message.reply_to_message:
            tid = update.message.reply_to_message.from_user.id
            state.admins.add(tid)
            await update.message.reply_text(f"✅ **SUB-ADMIN ADDED:** `{tid}`")
        else:
            await update.message.reply_text("❌ Reply to a user to make them admin!")

    elif cmd == "deladmin":
        if update.message.reply_to_message:
            tid = update.message.reply_to_message.from_user.id
            state.admins.discard(tid)
            await update.message.reply_text(f"❌ **ADMIN REMOVED:** `{tid}`")
        else:
            await update.message.reply_text("❌ Reply to an admin to remove them!")

    elif cmd == "adminlist":
        if state.admins:
            lines = "\n".join(f"👤 `{a}`" for a in state.admins)
            await update.message.reply_text(f"🛡️ **SUB-ADMINS ({len(state.admins)}):**\n{lines}")
        else:
            await update.message.reply_text("🛡️ No sub-admins yet!")

    elif cmd == "promotebots":
        if not state.worker_bots:
            await update.message.reply_text("❌ No worker bots!"); return
        status_msg = await update.message.reply_text("🛡️ PROMOTING WORKER BOTS...")
        ok = 0
        for bot in state.worker_bots:
            try:
                await state.leader_bot.promote_chat_member(
                    chat_id=chat_id, user_id=bot.id,
                    can_change_info=True, can_delete_messages=True,
                    can_invite_users=True, can_restrict_members=True,
                    can_pin_messages=True, can_manage_chat=True,
                )
                ok += 1
            except Exception as exc:
                Logger.warn(f"Promote failed for {bot.id}: {exc}")
        await status_msg.edit_text(f"✅ {ok}/{len(state.worker_bots)} BOTS PROMOTED!")

    # ── INFO COMMANDS ────────────────────────────────────────────────────────

    elif cmd == "uptime":
        up = await Utils.get_uptime()
        await update.message.reply_text(f"⏳ **V4 UPTIME:** `{up}`")

    elif cmd == "status":
        stats    = state.get_stats()
        sys_info = await Utils.get_sys_stats()
        lname    = getattr(state.leader_bot, "username", "?")
        await update.message.reply_text(
            f"📊 **V4 ULTIMATE STATUS**\n\n"
            f"🤖 **Leader:** @{lname}\n"
            f"👥 **Workers:** {stats['workers']}\n"
            f"⚔️ **Active Raids:** {stats['active_raids']}\n"
            f"👑 **Sub-Admins:** {stats['admins']}\n"
            f"📨 **Messages:** {stats['total_msgs']}\n"
            f"📛 **Name Changes:** {stats['total_nc']}\n"
            f"⏱️ **Uptime:** {stats['uptime']}\n\n"
            f"{sys_info}"
        )

    elif cmd == "ping":
        t0  = time.time()
        msg = await update.message.reply_text("🏓 **PONG!**")
        ms  = int((time.time() - t0) * 1000)
        await msg.edit_text(f"🚀 **V4 LATENCY:** `{ms}ms`\n💚 **STATUS:** ONLINE")

    elif cmd == "id":
        tgt = (update.message.reply_to_message.from_user
               if update.message.reply_to_message else update.effective_user)
        await update.message.reply_text(
            f"📌 **User ID:** `{tgt.id}`\n👥 **Chat ID:** `{chat_id}`"
        )

    elif cmd == "activebots":
        bots = state.all_bots()
        if bots:
            lines = "\n".join(
                f"{i}. @{b.username}" if b.username else f"{i}. ID:{b.id}"
                for i, b in enumerate(bots, 1)
            )
            await update.message.reply_text(f"🤖 **ACTIVE BOTS ({len(bots)}):**\n\n{lines}")
        else:
            await update.message.reply_text("🤖 No active bots!")

    elif cmd == "setprefix":
        if not args:
            await update.message.reply_text("Usage: .setprefix <symbol>"); return
        old = state.prefix
        state.prefix = args[0]
        await update.message.reply_text(f"⚙️ **PREFIX:** `{old}` → `{state.prefix}`")

    elif cmd == "menu":
        page = args[0] if args else "1"
        if page == "3":
            await update.message.reply_text(make_menu3())
        elif page == "2":
            await update.message.reply_text(make_menu2())
        else:
            await update.message.reply_text(make_menu())

    # ── EXTRAS: TTS / SONG / YT / AILOGO / AUTOREACT ─────────────────────────

    elif cmd == "tts":
        if not args:
            await update.message.reply_text("Usage: .tts <text>"); return
        await ExtrasEngine.tts(update, " ".join(args))

    elif cmd == "song":
        if not args:
            await update.message.reply_text("Usage: .song <song name>"); return
        await ExtrasEngine.song(update, " ".join(args))

    elif cmd == "yt":
        if not args:
            await update.message.reply_text("Usage: .yt <search query>"); return
        await ExtrasEngine.search_youtube(update, " ".join(args), "📺")

    elif cmd == "ailogo":
        if not args:
            await update.message.reply_text("Usage: .ailogo <text>"); return
        await ExtrasEngine.ailogo(update, " ".join(args))

    elif cmd == "autoreact":
        if not args:
            await update.message.reply_text("Usage: .autoreact <emoji>"); return
        state.autoreact_chats[chat_id] = args[0]
        await update.message.reply_text(f"🧿 **AUTO-REACT SET:** {args[0]} (every message in this chat)")

    elif cmd == "stopautoreact":
        if chat_id in state.autoreact_chats:
            del state.autoreact_chats[chat_id]
            await update.message.reply_text("🛑 AUTO-REACT STOPPED.")
        else:
            await update.message.reply_text("❌ No autoreact active.")

    # ── FUN COMMANDS ─────────────────────────────────────────────────────────

    elif cmd == "ghostping":
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to someone's message to ghost ping them!"); return
        target = update.message.reply_to_message.from_user
        await FunEngine.ghost_ping(chat_id, target.id, target.first_name)
        await update.message.reply_text(f"👻 **GHOST PING STARTED** on {target.first_name}!")

    elif cmd == "stopghostping":
        ok = state.stop_group_tasks(chat_id, "ghost_ping")
        await update.message.reply_text("🛑 GHOST PING STOPPED" if ok else "❌ No active ghost ping")

    elif cmd == "confuse":
        if not args:
            await update.message.reply_text("Usage: .confuse <text>"); return
        await FunEngine.confuse(update, " ".join(args))

    elif cmd == "glitchtext":
        if not args:
            await update.message.reply_text("Usage: .glitchtext <text>"); return
        await FunEngine.glitchtext(update, " ".join(args))

    elif cmd == "bannergen":
        if not args:
            await update.message.reply_text("Usage: .bannergen <text>"); return
        await FunEngine.bannergen(update, " ".join(args))

    elif cmd == "countdown":
        if not args or not args[0].isdigit():
            await update.message.reply_text("Usage: .countdown <number 1-60>"); return
        await FunEngine.countdown(update, int(args[0]))

    elif cmd == "pfploop":
        await FunEngine.pfploop(update)

    elif cmd == "stoppfploop":
        ok = state.stop_group_tasks(chat_id, "pfploop")
        await update.message.reply_text("🛑 PFP LOOP STOPPED" if ok else "❌ No active PFP loop")

    elif cmd == "purge":
        n = int(args[0]) if args and args[0].isdigit() else 10
        await FunEngine.purge(update, n)

    elif cmd == "pin":
        await FunEngine.pin(update)

    elif cmd == "tagall":
        await FunEngine.tagall(update)

    elif cmd == "poll":
        if not args:
            await update.message.reply_text("Usage: .poll <question>"); return
        await FunEngine.poll(update, " ".join(args))

    elif cmd == "roast":
        if not args:
            await update.message.reply_text("Usage: .roast <name / @user>"); return
        await FunEngine.roast(update, " ".join(args))

    elif cmd == "battle":
        if len(args) < 2:
            await update.message.reply_text("Usage: .battle <user1> <user2>"); return
        await FunEngine.battle(update, args[0], args[1])

    elif cmd == "dice":
        await FunEngine.dice(update)

    # ── ATTACK ENGINE COMMANDS ────────────────────────────────────────────────

    elif cmd == "hack":
        if not args:
            await update.message.reply_text("Usage: .hack <target name>"); return
        await AttackEngine.hack(update, " ".join(args))

    elif cmd == "impersonate":
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to target's message!"); return
        tname = update.message.reply_to_message.from_user.first_name
        await AttackEngine.impersonate(chat_id, tname)
        await update.message.reply_text(f"🎭 **IMPERSONATING** {tname}!")

    elif cmd == "stopimpersonate":
        ok = state.stop_group_tasks(chat_id, "impersonate")
        await update.message.reply_text("🛑 IMPERSONATE STOPPED" if ok else "❌ No active impersonate")

    elif cmd == "floodname":
        if not args:
            await update.message.reply_text("Usage: .floodname <text>"); return
        await AttackEngine.floodname(chat_id, " ".join(args))
        await update.message.reply_text(f"⌨️ **FLOODNAME STARTED:** `{' '.join(args)}`")

    elif cmd == "stopfloodname":
        ok = state.stop_group_tasks(chat_id, "floodname")
        await update.message.reply_text("🛑 FLOODNAME STOPPED" if ok else "❌ No active floodname")

    elif cmd == "massdm":
        if not args:
            await update.message.reply_text("Usage: .massdm <text> (reply to target)"); return
        await AttackEngine.massdm(update, " ".join(args))

    elif cmd == "faketyping":
        await AttackEngine.faketyping(chat_id)
        await update.message.reply_text("⌨️ **FAKE TYPING STARTED** — all bots typing forever!")

    elif cmd == "stopfaketyping":
        ok = state.stop_group_tasks(chat_id, "faketyping")
        await update.message.reply_text("🛑 FAKE TYPING STOPPED" if ok else "❌ No active fake typing")

    elif cmd == "fakeonline":
        await AttackEngine.fakeonline(chat_id)
        await update.message.reply_text("🟢 **FAKE ONLINE STARTED** — bots will stay 'recently seen'!")

    elif cmd == "stopfakeonline":
        ok = state.stop_group_tasks(chat_id, "fakeonline")
        await update.message.reply_text("🛑 FAKE ONLINE STOPPED" if ok else "❌ No active fake online")

    elif cmd == "antibot":
        state.antibot_chats.add(chat_id)
        await update.message.reply_text("🛡️ **ANTIBOT ACTIVE** — enemy bots will be attacked on join!")

    elif cmd == "stopantibot":
        state.antibot_chats.discard(chat_id)
        await update.message.reply_text("🛑 ANTIBOT DEACTIVATED")

    # ── TROLL / CHAOS COMMANDS ────────────────────────────────────────────────

    elif cmd == "spoiler":
        if not args:
            await update.message.reply_text("Usage: .spoiler <text>"); return
        raw = " ".join(args)
        # Escape MarkdownV2 special chars except we wrap in spoiler
        esc = re.sub(r'([_*\[\]()~`>#+=|{}.!\\-])', r'\\\1', raw)
        try:
            await state.leader_bot.send_message(
                chat_id=chat_id, text=f"||{esc}||", parse_mode="MarkdownV2"
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ Spoiler Error: {exc}")

    elif cmd == "reverse":
        if not args:
            await update.message.reply_text("Usage: .reverse <text>"); return
        rev = " ".join(args[::-1])
        await state.leader_bot.send_message(chat_id=chat_id, text=f"🔄 {rev}")

    elif cmd == "mock":
        if not args:
            await update.message.reply_text("Usage: .mock <text>"); return
        result = []
        i = 0
        for c in " ".join(args):
            if c.isalpha():
                result.append(c.upper() if i % 2 == 0 else c.lower())
                i += 1
            else:
                result.append(c)
        await state.leader_bot.send_message(chat_id=chat_id, text="🧽 " + "".join(result))

    # ── SPY / INFO COMMANDS ───────────────────────────────────────────────────

    elif cmd == "whois":
        await SpyEngine.whois(update)

    elif cmd == "chatinfo":
        await SpyEngine.chatinfo(update)

    elif cmd == "topspammer":
        await SpyEngine.topspammer(update)

    elif cmd == "botcheck":
        await SpyEngine.botcheck(update)

    # ── MEDIA / CREATIVE COMMANDS ─────────────────────────────────────────────

    elif cmd == "quote":
        await MediaTools.quote(update)

    elif cmd == "stealsticker":
        await MediaTools.stealsticker(update)

    elif cmd == "colortext":
        if len(args) < 2:
            await update.message.reply_text("Usage: .colortext <HEX> <text>  e.g. .colortext FF0000 Hello"); return
        await MediaTools.colortext(update, args[0], " ".join(args[1:]))

    elif cmd == "meme":
        joined = " ".join(args)
        if "|" not in joined:
            await update.message.reply_text("Usage: .meme <top text> | <bottom text>"); return
        parts = joined.split("|", 1)
        await MediaTools.meme(update, parts[0].strip(), parts[1].strip())

    # ── AUTOMATION COMMANDS ───────────────────────────────────────────────────

    elif cmd == "schedule":
        if len(args) < 2 or not args[0].isdigit():
            await update.message.reply_text("Usage: .schedule <seconds> <text>"); return
        await AutoEngine.schedule(update, int(args[0]), " ".join(args[1:]))

    elif cmd == "repeat":
        if len(args) < 2 or not args[0].isdigit():
            await update.message.reply_text("Usage: .repeat <n> <text>"); return
        await AutoEngine.repeat(update, int(args[0]), " ".join(args[1:]))

    elif cmd == "mirror":
        if not args:
            await update.message.reply_text("Usage: .mirror <dest_chat_id>"); return
        await AutoEngine.setup_mirror(update, args[0])

    elif cmd == "stopmirror":
        ok = AutoEngine.stop_mirror(chat_id)
        await update.message.reply_text("🛑 MIRROR STOPPED" if ok else "❌ No active mirror")

    elif cmd == "welcome":
        if not args:
            await update.message.reply_text("Usage: .welcome <text>  (use {name} for member's name)"); return
        await AutoEngine.set_welcome(update, " ".join(args))

    elif cmd == "stopwelcome":
        if chat_id in state.welcome_msgs:
            del state.welcome_msgs[chat_id]
            await update.message.reply_text("🛑 WELCOME MESSAGE REMOVED")
        else:
            await update.message.reply_text("❌ No welcome message set")

    # ── AI ENGINE ─────────────────────────────────────────────────────────────

    elif cmd == "ai":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}ai <question>"); return
        await AIEngine.ai(update, " ".join(args))

    elif cmd == "autoreply":
        # Format: .autoreply trigger -> response
        raw = " ".join(args)
        if "->" not in raw:
            await update.message.reply_text(f"Usage: {state.prefix}autoreply <trigger> -> <response>"); return
        trigger, _, response = raw.partition("->")
        AIEngine.set_autoreply(chat_id, trigger.strip(), response.strip())
        await update.message.reply_text(f"✅ Auto-reply set: `{trigger.strip()}` → {response.strip()[:50]}")

    elif cmd == "delautoreply":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}delautoreply <trigger>"); return
        ok = AIEngine.del_autoreply(chat_id, " ".join(args))
        await update.message.reply_text("✅ Deleted" if ok else "❌ Trigger not found")

    elif cmd == "autoreplies":
        await update.message.reply_text(AIEngine.list_autoreplies(chat_id))

    # ── SECURITY ENGINE ───────────────────────────────────────────────────────

    elif cmd == "lockdown":
        await SecurityEngine.lockdown(update, restore=False)

    elif cmd == "unlock":
        await SecurityEngine.lockdown(update, restore=True)

    elif cmd == "shadowban":
        await SecurityEngine.shadowban(update)

    elif cmd == "unshadowban":
        await SecurityEngine.unshadowban(update)

    elif cmd == "spamshield":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}spamshield <word>"); return
        await SecurityEngine.spamshield(update, args[0])

    elif cmd == "removeshield":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}removeshield <word>"); return
        await SecurityEngine.removeshield(update, args[0])

    elif cmd == "slowmode":
        if not args or not args[0].isdigit():
            await update.message.reply_text(f"Usage: {state.prefix}slowmode <0-360>"); return
        await SecurityEngine.slowmode(update, min(int(args[0]), 360))

    elif cmd == "captcha":
        if chat_id in state.captcha_chats:
            state.captcha_chats.discard(chat_id)
            await update.message.reply_text("🛑 **CAPTCHA OFF** — new members join freely.")
        else:
            state.captcha_chats.add(chat_id)
            await update.message.reply_text(
                "🛡️ **CAPTCHA ON**\n\n"
                "Every new member gets a math challenge.\n"
                "❌ Wrong / no answer in 60s → auto-kicked!\n"
                "✅ Correct → welcomed automatically."
            )

    # ── NETWORK ENGINE ────────────────────────────────────────────────────────

    elif cmd == "broadcast":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}broadcast <text>"); return
        await NetworkEngine.broadcast(update, " ".join(args))

    elif cmd == "swarmjoin":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}swarmjoin <invite link>"); return
        await NetworkEngine.swarmjoin(update, args[0])

    elif cmd == "swarmscan":
        await NetworkEngine.swarmscan(update)

    elif cmd == "swarmadd":
        await NetworkEngine.swarmadd(update)

    elif cmd == "crosspost":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}crosspost <id1,id2,...> (reply to msg)"); return
        await NetworkEngine.crosspost(update, args[0])

    # ── HARASS ENGINE ─────────────────────────────────────────────────────────

    elif cmd == "nuke":
        t = " ".join(args) if args else "☠️ V4 NUKE ☠️"
        await HarassEngine.nuke(update, t)

    elif cmd == "stopnuke":
        await HarassEngine.stopnuke(update)

    elif cmd == "blitz":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}blitz <text> [count]"); return
        count = int(args[-1]) if len(args) > 1 and args[-1].isdigit() else 1
        text_ = " ".join(args[:-1] if count > 1 else args)
        await HarassEngine.blitz(update, text_, min(count, 5))

    elif cmd == "tagstorm":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}tagstorm <@user> [count]"); return
        count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 20
        await HarassEngine.tagstorm(update, args[0], min(count, 50))

    elif cmd == "void":
        n = int(args[0]) if args and args[0].isdigit() else 50
        await HarassEngine.void(update, min(n, 100))

    elif cmd == "pinflood":
        await HarassEngine.pinflood(update)

    elif cmd == "fwdflood":
        n = int(args[0]) if args and args[0].isdigit() else 10
        await HarassEngine.fwdflood(update, min(n, 50))

    elif cmd == "echoflood":
        if chat_id in state.echo_chats:
            state.echo_chats.discard(chat_id)
            await update.message.reply_text("🛑 ECHO FLOOD OFF")
        else:
            state.echo_chats.add(chat_id)
            await update.message.reply_text("🔊 **ECHO FLOOD ON** — every message echoed back!")

    elif cmd == "quoteflood":
        if chat_id in state.quoteflood_chats:
            state.quoteflood_chats.discard(chat_id)
            await update.message.reply_text("🛑 QUOTE FLOOD OFF")
        else:
            state.quoteflood_chats.add(chat_id)
            await update.message.reply_text("💬 **QUOTE FLOOD ON** — every message will be styled-quoted!")

    elif cmd == "reactionspam":
        if chat_id in state.reaction_spam_chats:
            state.reaction_spam_chats.discard(chat_id)
            await update.message.reply_text("🛑 REACTION SPAM OFF")
        else:
            state.reaction_spam_chats.add(chat_id)
            await update.message.reply_text("😈 **REACTION SPAM ON** — every message bombed with reactions!")

    elif cmd == "titleattack":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}titleattack <enemy name>"); return
        enemy = " ".join(args)
        _insults = [f"☠️ {enemy} FINISHED ☠️", f"💀 {enemy} EXPOSED 💀",
                    f"🔥 {enemy} BURNED 🔥",   f"⚡ {enemy} DEAD ⚡",
                    f"😈 {enemy} HACKED 😈",    f"🤡 {enemy} = JOKER 🤡"]
        _ti = [0]
        def _tfn():
            r = _insults[_ti[0] % len(_insults)]; _ti[0] += 1; return r
        state.add_group_tasks(chat_id, "titleattack", NameChangeEngine._make_tasks(chat_id, _tfn))
        await update.message.reply_text(f"⚔️ **TITLE ATTACK** on **{enemy}** — ACTIVE!\n💀 Enemy's group name is now ours.")

    elif cmd == "stoptitleattack":
        ok = state.stop_group_tasks(chat_id, "titleattack")
        await update.message.reply_text("🛑 TITLE ATTACK STOPPED" if ok else "❌ None active")

    elif cmd == "dmflood":
        if len(args) < 2 or not args[0].isdigit():
            await update.message.reply_text(f"Usage: {state.prefix}dmflood <count> <text> (reply to target)"); return
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to target user!"); return
        n = min(int(args[0]), 30)
        txt = " ".join(args[1:])
        target_id = update.message.reply_to_message.from_user.id
        nb = max(1, len(state.all_bots()))
        per_bot = max(1, n // nb)
        sent_ = 0
        for dbot in state.all_bots():
            for _ in range(per_bot):
                try:
                    await dbot.send_message(chat_id=target_id, text=txt)
                    sent_ += 1
                    await asyncio.sleep(0.1)
                except Exception:
                    pass
        await update.message.reply_text(f"📨 **DM FLOOD** — {sent_} DMs fired at target! 💀")

    # ── MONITOR ENGINE ────────────────────────────────────────────────────────

    elif cmd == "snipe":
        n = int(args[0]) if args and args[0].isdigit() else 5
        await MonitorEngine.snipe(update, min(n, 10))

    elif cmd == "watch":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}watch <keyword>"); return
        await MonitorEngine.watch(update, " ".join(args))

    elif cmd == "unwatch":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}unwatch <keyword>"); return
        await MonitorEngine.unwatch(update, " ".join(args))

    elif cmd == "editsnipper":
        await MonitorEngine.editsnipper(update)

    elif cmd == "exportlogs":
        await MonitorEngine.exportlogs(update)

    elif cmd == "activity":
        await MonitorEngine.activitymap(update)

    # ── GAME ENGINE ───────────────────────────────────────────────────────────

    elif cmd == "trivia":
        asyncio.create_task(GameEngine.trivia(update))

    elif cmd == "roulette":
        await GameEngine.roulette(update)

    elif cmd == "scoreboard":
        await GameEngine.scoreboard(update)

    # ── CREATIVE ENGINE ───────────────────────────────────────────────────────

    elif cmd == "ascii":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}ascii <text>"); return
        await CreativeEngine.ascii_art(update, " ".join(args))

    elif cmd == "encrypt":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}encrypt <text>"); return
        await CreativeEngine.encrypt(update, " ".join(args))

    elif cmd == "decrypt":
        if not args:
            await update.message.reply_text(f"Usage: {state.prefix}decrypt <text>"); return
        await CreativeEngine.decrypt(update, " ".join(args))

    elif cmd == "namecard":
        await CreativeEngine.namecard(update)

    elif cmd == "fakechat":
        if len(args) < 3:
            await update.message.reply_text(f"Usage: {state.prefix}fakechat <user1> <user2> <message>"); return
        await CreativeEngine.fakechat(update, args[0], args[1], " ".join(args[2:]))

    # ── YT PICK ───────────────────────────────────────────────────────────────

    elif cmd == "ytpick":
        if not args or not args[0].isdigit():
            await update.message.reply_text(f"Usage: {state.prefix}ytpick <1-10>"); return
        idx_pick = int(args[0]) - 1
        results  = state.yt_results.get(chat_id)
        if not results:
            await update.message.reply_text("❌ No YT results! Run .yt <query> first"); return
        if idx_pick < 0 or idx_pick >= len(results):
            await update.message.reply_text(f"❌ Pick between 1 and {len(results)}"); return
        vtitle, vurl, _ = results[idx_pick]
        await update.message.reply_text(f"▶️ **{vtitle}**\n\n🔗 {vurl}")

    # ── BOT REPORT ────────────────────────────────────────────────────────────

    elif cmd == "botreport":
        if not state.leader_bot:
            await update.message.reply_text("❌ Leader bot not ready"); return
        await update.message.reply_text("📊 Generating bot report... please wait.")
        lines = [
            "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━",
            "  🤖 V4 ULTIMATE BOT REPORT",
            "━━━━⊱⋆⊰━━━━━━━━⊱⋆⊰━━━\n",
        ]
        all_bots = state.all_bots()
        lines.append(f"🔢 Total bots: **{len(all_bots)}**")
        lines.append(f"👑 Leader + {len(state.worker_bots)} workers\n")
        lines.append("━━━ Bot Status ━━━")
        for i, bot in enumerate(all_bots):
            try:
                me = await bot.get_me()
                role = "👑 LEADER" if i == 0 else f"⚡ WORKER {i}"
                lines.append(f"{role}: @{me.username} (`{me.id}`)")
            except Exception as e:
                lines.append(f"❌ Bot {i}: error — {e}")
        lines.append(f"\n━━━ Known Groups ({len(state.known_chats)}) ━━━")
        gc_count = 0
        for cid in list(state.known_chats)[:20]:
            try:
                chat = await state.leader_bot.get_chat(cid)
                gc_count += 1
                mc = chat.member_count if hasattr(chat, "member_count") else "?"
                lines.append(f"📌 **{chat.title}** | ID: `{cid}` | Members: {mc}")
            except Exception:
                lines.append(f"📌 `{cid}` — (unavailable)")
        if len(state.known_chats) > 20:
            lines.append(f"... and {len(state.known_chats) - 20} more")
        active_task_chats = len(state.group_tasks)
        lines.append(f"\n⚔️ Active raids/tasks: **{state.active_raids}** across {active_task_chats} chats")
        st = state.get_stats()
        lines.append(f"⏱️ Uptime: **{st['uptime']}**")
        lines.append(f"💬 Total msgs sent: **{st['total_msgs']}**")
        lines.append(f"🔄 Total NC changes: **{st['total_nc']}**")
        lines.append("\n━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("⚡ *V4 ULTIMATE SWARM*")
        report = "\n".join(lines)
        try:
            await state.leader_bot.send_message(
                chat_id=Config.OWNER_ID, text=report, parse_mode="Markdown"
            )
            await update.message.reply_text("✅ **Bot report sent to your DM!**")
        except Exception as e:
            await update.message.reply_text(f"❌ DM failed: {e}\n\n{report[:2000]}")

    # ── GC LIST ───────────────────────────────────────────────────────────────

    elif cmd == "gclist":
        if not state.known_chats:
            await update.message.reply_text("❌ No known groups yet (bots haven't seen any)"); return
        lines = [f"📋 **Known Groups — {len(state.known_chats)} total**\n"]
        for idx2, cid in enumerate(list(state.known_chats), 1):
            try:
                chat = await state.leader_bot.get_chat(cid)
                mc   = getattr(chat, "member_count", "?")
                lines.append(f"{idx2}. **{chat.title}** | `{cid}` | 👥 {mc}")
            except Exception:
                lines.append(f"{idx2}. `{cid}` — (unavailable)")
        await update.message.reply_text("\n".join(lines)[:4000], parse_mode="Markdown")

    # ── WARN SYSTEM ───────────────────────────────────────────────────────────

    elif cmd == "warn":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to warn them"); return
        uid  = target_user.id
        name = target_user.first_name
        state.warn_counts.setdefault(chat_id, {})
        state.warn_counts[chat_id][uid] = state.warn_counts[chat_id].get(uid, 0) + 1
        count = state.warn_counts[chat_id][uid]
        reason = " ".join(args) if args else "No reason given"
        if count >= 3:
            state.warn_counts[chat_id][uid] = 0
            try:
                await state.leader_bot.ban_chat_member(chat_id=chat_id, user_id=uid)
                await asyncio.sleep(1)
                await state.leader_bot.unban_chat_member(chat_id=chat_id, user_id=uid)
            except Exception:
                pass
            await update.message.reply_text(
                f"☠️ [{name}](tg://user?id={uid}) ko **3 warnings** ke baad **KICK** kar diya gaya!\n"
                f"📝 Last reason: {reason}",
                parse_mode="Markdown"
            )
        else:
            bars = "🟥" * count + "⬜" * (3 - count)
            await update.message.reply_text(
                f"⚠️ **WARNING {count}/3** — [{name}](tg://user?id={uid})\n\n"
                f"📝 Reason: {reason}\n"
                f"Progress: {bars}\n\n"
                f"3 warnings = auto-kick! ☠️",
                parse_mode="Markdown"
            )

    elif cmd == "warns":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to check their warns"); return
        uid   = target_user.id
        name  = target_user.first_name
        count = state.warn_counts.get(chat_id, {}).get(uid, 0)
        bars  = "🟥" * count + "⬜" * (3 - count)
        await update.message.reply_text(
            f"📋 **Warnings for** [{name}](tg://user?id={uid})\n\n"
            f"Count: **{count}/3**\n"
            f"Progress: {bars}",
            parse_mode="Markdown"
        )

    elif cmd == "clearwarn":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to clear their warns"); return
        uid  = target_user.id
        name = target_user.first_name
        state.warn_counts.setdefault(chat_id, {})[uid] = 0
        await update.message.reply_text(
            f"✅ [{name}](tg://user?id={uid}) ki **saari warnings clear** kar di!\n💚 Fresh start!",
            parse_mode="Markdown"
        )

    # ── AFK MODE ──────────────────────────────────────────────────────────────

    elif cmd == "afk":
        reason = " ".join(args) if args else "Busy hoon, baad mein aaunga"
        state.afk_msg = reason
        await update.message.reply_text(
            f"😴 **AFK Mode ON**\n\n"
            f"💬 Message: _{reason}_\n\n"
            f"Anyone who mentions you will get an auto-reply!\n"
            f"Type `.back` to turn AFK off.",
            parse_mode="Markdown"
        )

    elif cmd == "back":
        if state.afk_msg is None:
            await update.message.reply_text("ℹ️ You weren't AFK!"); return
        state.afk_msg = None
        await update.message.reply_text(
            "✅ **AFK Mode OFF** — Welcome back! 🔥",
            parse_mode="Markdown"
        )

    # ── INVITE LINK ───────────────────────────────────────────────────────────

    elif cmd == "invitelink":
        try:
            link = await state.leader_bot.export_chat_invite_link(chat_id=chat_id)
            chat = await state.leader_bot.get_chat(chat_id)
            await update.message.reply_text(
                f"🔗 **Invite Link for {chat.title}**\n\n`{link}`\n\n"
                f"Share this to invite people!",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Failed: {e}")

    # ── MUTE / UNMUTE SPECIFIC USER ───────────────────────────────────────────

    elif cmd == "smute":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to mute them"); return
        try:
            from telegram import ChatPermissions
            await state.leader_bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_user.id,
                permissions=ChatPermissions(can_send_messages=False)
            )
            await update.message.reply_text(
                f"🔇 [{target_user.first_name}](tg://user?id={target_user.id}) **𝗠𝗨𝗧𝗘𝗗** ✅\n"
                f"Use `.sunmute` (reply) 𝗧𝗢 𝗨𝗡𝗠𝗨𝗧𝗘.",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Mute failed: {e}")

    elif cmd == "sunmute":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ 𝗥𝗘𝗣𝗟𝗬 𝗧𝗢 𝗔 𝗨𝗦𝗘𝗥 𝗧𝗢 𝗨𝗡𝗠𝗨𝗧𝗘 𝗧𝗛𝗘𝗠"); return
        try:
            from telegram import ChatPermissions
            await state.leader_bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_user.id,
                permissions=ChatPermissions(
                    can_send_messages=True,
                    can_send_media_messages=True,
                    can_send_polls=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True,
                )
            )
            await update.message.reply_text(
                f"🔊 [{target_user.first_name}](tg://user?id={target_user.id}) **𝗨𝗡𝗠𝗨𝗧𝗘𝗗** ✅",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ 𝗨𝗡𝗠𝗨𝗧𝗘 𝗙𝗔𝗜𝗟𝗘𝗗: {e}")

    # ── PROMOTE / DEMOTE USER ─────────────────────────────────────────────────

    elif cmd == "spromote":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ 𝗥𝗘𝗣𝗟𝗬 𝗧𝗢 𝗔 𝗨𝗦𝗘𝗥 "); return
        title_str = " ".join(args) if args else ""
        try:
            from telegram import ChatAdministratorRights
            await state.leader_bot.promote_chat_member(
                chat_id=chat_id,
                user_id=target_user.id,
                can_change_info=True,
                can_delete_messages=True,
                can_invite_users=True,
                can_restrict_members=True,
                can_pin_messages=True,
            )
            if title_str:
                try:
                    await state.leader_bot.set_chat_administrator_custom_title(
                        chat_id=chat_id, user_id=target_user.id, custom_title=title_str[:16]
                    )
                except Exception:
                    pass
            await update.message.reply_text(
                f"👑 [{target_user.first_name}](tg://user?id={target_user.id}) **𝗣𝗥𝗢𝗠𝗢𝗧𝗘𝗗** 🎉"
                + (f"\n🏷️ Title: _{title_str}_" if title_str else ""),
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ 𝗣𝗥𝗢𝗠𝗢𝗧𝗘 𝗙𝗔𝗜𝗟𝗘𝗗: {e}")

    elif cmd == "sdemote":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ 𝗥𝗘𝗣𝗟𝗬 𝗧𝗢 𝗔 𝗨𝗦𝗘𝗥"); return
        try:
            await state.leader_bot.promote_chat_member(
                chat_id=chat_id,
                user_id=target_user.id,
                can_change_info=False,
                can_delete_messages=False,
                can_invite_users=False,
                can_restrict_members=False,
                can_pin_messages=False,
            )
            await update.message.reply_text(
                f"⬇️ [{target_user.first_name}](tg://user?id={target_user.id}) **𝗗𝗘𝗠𝗢𝗧𝗘𝗗!** ✅",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ 𝗗𝗘𝗠𝗢𝗧𝗘 𝗙𝗔𝗜𝗟𝗘𝗗: {e}")

    # ── REMIND ────────────────────────────────────────────────────────────────

    elif cmd == "remind":
        if len(args) < 2 or not args[0].isdigit():
            await update.message.reply_text("Usage: .remind <seconds> <message>"); return
        secs = int(args[0])
        msg_remind = " ".join(args[1:])
        await update.message.reply_text(
            f"⏰ **Reminder set!**\n\n"
            f"💬 Message: _{msg_remind}_\n"
            f"⏱️ In: **{secs} seconds**\n\n"
            f"I'll DM you when the time's up!",
            parse_mode="Markdown"
        )
        async def _remind_task(s=secs, m=msg_remind, uid=user_id):
            await asyncio.sleep(s)
            try:
                await state.leader_bot.send_message(
                    chat_id=uid,
                    text=f"⏰ **REMINDER!**\n\n🔔 {m}\n\n━━━━━━━━━\n⚡ *V4 ULTIMATE*",
                    parse_mode="Markdown"
                )
            except Exception:
                pass
        asyncio.create_task(_remind_task())

    # ── NOTES (personal notepad) ──────────────────────────────────────────────

    elif cmd == "note":
        if len(args) < 2:
            await update.message.reply_text("Usage: .note <name> <text>"); return
        note_name = args[0].lower()
        note_text = " ".join(args[1:])
        state.notes[note_name] = note_text
        await update.message.reply_text(
            f"📝 **Note saved!**\n\n"
            f"🏷️ Name: `{note_name}`\n"
            f"💬 Text: {note_text}\n\n"
            f"Get it with `.get {note_name}`",
            parse_mode="Markdown"
        )

    elif cmd == "get":
        if not args:
            await update.message.reply_text("Usage: .get <name>"); return
        note_name = args[0].lower()
        note_text = state.notes.get(note_name)
        if not note_text:
            await update.message.reply_text(f"❌ No note named `{note_name}`", parse_mode="Markdown"); return
        await update.message.reply_text(
            f"📝 **Note: `{note_name}`**\n\n{note_text}",
            parse_mode="Markdown"
        )

    elif cmd == "notes":
        if not state.notes:
            await update.message.reply_text("📝 No notes saved yet! Use `.note <name> <text>`"); return
        lines_n = ["📓 **Your Saved Notes:**\n"]
        for i, (n, t) in enumerate(state.notes.items(), 1):
            lines_n.append(f"{i}. `{n}` — {t[:50]}{'...' if len(t) > 50 else ''}")
        lines_n.append(f"\n💡 Get: `.get <name>` | Delete: `.delnote <name>`")
        await update.message.reply_text("\n".join(lines_n), parse_mode="Markdown")

    elif cmd == "delnote":
        if not args:
            await update.message.reply_text("Usage: .delnote <name>"); return
        note_name = args[0].lower()
        if note_name not in state.notes:
            await update.message.reply_text(f"❌ No note named `{note_name}`", parse_mode="Markdown"); return
        del state.notes[note_name]
        await update.message.reply_text(f"🗑️ Note `{note_name}` deleted!", parse_mode="Markdown")

    # ── KICK USER ─────────────────────────────────────────────────────────────

    elif cmd == "kick":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to kick them"); return
        try:
            await state.leader_bot.ban_chat_member(chat_id=chat_id, user_id=target_user.id)
            await asyncio.sleep(0.5)
            await state.leader_bot.unban_chat_member(chat_id=chat_id, user_id=target_user.id)
            await update.message.reply_text(
                f"👟💥 [{target_user.first_name}](tg://user?id={target_user.id}) **𝗞𝗜𝗖𝗞𝗘𝗗** ☠️",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ Kick failed: {e}")

    # ── BAN USER ──────────────────────────────────────────────────────────────

    elif cmd == "ban":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ Reply to a user to ban them"); return
        reason = " ".join(args) if args else "No reason"
        try:
            await state.leader_bot.ban_chat_member(chat_id=chat_id, user_id=target_user.id)
            await update.message.reply_text(
                f"🔨 [{target_user.first_name}](tg://user?id={target_user.id}) **𝗣𝗘𝗥𝗠𝗔𝗡𝗘𝗡𝗧𝗟𝗬 𝗕𝗔𝗡𝗡𝗘𝗗!** 💀\n"
                f"📝 Reason: {reason}",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ 𝗕𝗔𝗡 𝗙𝗔𝗜𝗟𝗘𝗗: {e}")

    elif cmd == "unban":
        target_user = None
        if update.message.reply_to_message:
            target_user = update.message.reply_to_message.from_user
        if not target_user:
            await update.message.reply_text("❌ 𝗥𝗘𝗣𝗟𝗬 𝗧𝗢 𝗔 𝗨𝗦𝗘𝗥"); return
        try:
            await state.leader_bot.unban_chat_member(chat_id=chat_id, user_id=target_user.id)
            await update.message.reply_text(
                f"✅ [{target_user.first_name}](tg://user?id={target_user.id}) **𝗨𝗡𝗕𝗔𝗡𝗡𝗘𝗗!**",
                parse_mode="Markdown"
            )
        except Exception as e:
            await update.message.reply_text(f"❌ 𝗨𝗡𝗕𝗔𝗡 𝗙𝗔𝗜𝗟𝗘𝗗: {e}")

    # ── STATS (per-group message count summary) ───────────────────────────────

    elif cmd == "groupstats":
        mc_data = state.msg_counts.get(chat_id, {})
        if not mc_data:
            await update.message.reply_text("📊 No stats yet for this group!"); return
        total_gc = sum(mc_data.values())
        lines_s = [f"📊 **Group Stats**\n\n💬 Total messages tracked: **{total_gc}**\n"]
        sorted_users = sorted(mc_data.items(), key=lambda x: x[1], reverse=True)[:10]
        for rank, (uid2, cnt2) in enumerate(sorted_users, 1):
            try:
                member = await state.leader_bot.get_chat_member(chat_id, uid2)
                uname = member.user.first_name
            except Exception:
                uname = str(uid2)
            bar = "█" * min(int(cnt2 / max(sorted_users[0][1], 1) * 10), 10)
            lines_s.append(f"{rank}. {uname} — **{cnt2}** msgs {bar}")
        await update.message.reply_text("\n".join(lines_s), parse_mode="Markdown")

    # ── DELETE BOT MESSAGES (clean up) ────────────────────────────────────────

    elif cmd == "clean":
        n_clean = int(args[0]) if args and args[0].isdigit() else 20
        deleted = 0
        async for msg in state.leader_bot.get_chat(chat_id).iter_messages() if False else []:
            pass
        await update.message.reply_text(
            f"🧹 **Clean command** — use `.purge <n>` to delete last N messages from bots."
        )


# ==============================================================================
# FUN ENGINE — GHOST PING / CONFUSE / COUNTDOWN / PFP LOOP / GLITCH TEXT
#            / BANNER GEN / PURGE / PIN / TAG ALL / POLL / ROAST / BATTLE / DICE
# ==============================================================================

try:
    import pyfiglet as _pyfiglet
    HAS_FIGLET = True
except ImportError:
    HAS_FIGLET = False


class FunEngine:

    ROASTS = [
        "🔥 {t} teri aukat ek abandoned GitHub repo se bhi kam hai — 0 stars, 0 forks, 0 purpose.",
        "💀 {t} itna useless hai ki uske birthday pe sirf echo 'happy bday' print hota hai.",
        "⚡ {t} teri personality ek 404 page hai — expected something, found nothing.",
        "🗡️ {t} tujhe duniya ne uninstall karna chaha but couldn't find the executable.",
        "🧠 {t} tera IQ aur WiFi password dono default hain — '12345'.",
        "👾 {t} teri life ka loading bar 100% pe stuck hai aur kuch nahi load hua.",
        "💣 {t} itna boring hai ki Windows XP startup sound bhi isse entertaining hai.",
        "🩸 {t} itna irrelevant hai ki tera naam autocomplete mein suggest hi nahi hota.",
        "☠️ {t} tera response time dial-up modem se bhi slow hai.",
        "🔱 {t} teri existence ek memory leak hai — resources waste, zero output.",
        "🎯 {t} itna weak hai ki uska shadow bhi alag direction mein chala jata hai.",
        "🌀 {t} teri life ka git log check kiya — no commits, no merges, sirf deletions.",
    ]

    _LOWER = "abcdefghijklmnopqrstuvwxyz"
    _UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    _FONTS = [
        ("𝗕𝗼𝗹𝗱",
         "𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇",
         "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭"),
        ("𝘐𝘵𝘢𝘭𝘪𝘤",
         "𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘴𝘵𝘶𝘷𝘸𝘹𝘺𝘻",
         "𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡"),
        ("Ｆｕｌｌｗｉｄｔｈ",
         "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
         "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"),
        ("ꜱᴍᴀʟʟ ᴄᴀᴘꜱ",
         "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ",
         "ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
        ("𝔉𝔯𝔞𝔨𝔱𝔲𝔯",
         "𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷",
         "𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ"),
    ]

    @staticmethod
    def _apply_font(text: str, lo_dst: str, hi_dst: str) -> str:
        lo_map = dict(zip(list(FunEngine._LOWER), list(lo_dst)))
        hi_map = dict(zip(list(FunEngine._UPPER), list(hi_dst)))
        return "".join(lo_map.get(c, hi_map.get(c, c)) for c in text)

    @staticmethod
    async def ghost_ping(chat_id: int, target_id: int, target_name: str):
        async def gp_loop(bot: Bot):
            while True:
                try:
                    msg = await bot.send_message(
                        chat_id=chat_id,
                        text=f"👻 [{target_name}](tg://user?id={target_id})",
                        parse_mode="Markdown",
                    )
                    await bot.delete_message(chat_id=chat_id, message_id=msg.message_id)
                    state.total_messages += 1
                    await asyncio.sleep(0)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(0.05)
        tasks = [asyncio.create_task(gp_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "ghost_ping", tasks)

    @staticmethod
    async def confuse(update: Update, text: str):
        chat_id = update.effective_chat.id
        lines = ["🌀 *CONFUSE MODE* 🌀\n"]
        for name, lo, hi in FunEngine._FONTS:
            converted = FunEngine._apply_font(text, lo, hi)
            lines.append(f"*{name}:* {converted}")
        try:
            await state.leader_bot.send_message(
                chat_id=chat_id, text="\n".join(lines), parse_mode="Markdown"
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ Confuse Error: {exc}")

    @staticmethod
    async def glitchtext(update: Update, text: str):
        chat_id  = update.effective_chat.id
        ZUP   = ['\u0300','\u0301','\u0302','\u0303','\u0304','\u0306','\u0307','\u0308',
                 '\u030a','\u030b','\u030d','\u030e','\u031a','\u033d','\u033e','\u033f',
                 '\u0346','\u034a','\u034b','\u034c','\u0350','\u0351','\u0352','\u0357',
                 '\u035b','\u0363','\u0364','\u0365','\u0366','\u0367','\u0368','\u0369',
                 '\u036a','\u036b','\u036c','\u036d','\u036e','\u036f']
        ZDOWN = ['\u0316','\u0317','\u0318','\u0319','\u031c','\u031d','\u031e','\u031f',
                 '\u0320','\u0324','\u0325','\u0326','\u0329','\u032a','\u032b','\u032c',
                 '\u032d','\u032e','\u032f','\u0330','\u0331','\u0332','\u0333','\u0339',
                 '\u033a','\u033b','\u033c','\u0345']
        result = []
        for c in text:
            result.append(c)
            for _ in range(random.randint(2, 5)):
                result.append(random.choice(ZUP))
            for _ in range(random.randint(1, 3)):
                result.append(random.choice(ZDOWN))
        try:
            await state.leader_bot.send_message(chat_id=chat_id, text="⚠️ " + "".join(result))
        except Exception as exc:
            await update.message.reply_text(f"❌ GlitchText Error: {exc}")

    @staticmethod
    async def bannergen(update: Update, text: str):
        chat_id = update.effective_chat.id
        if HAS_FIGLET:
            try:
                banner = _pyfiglet.figlet_format(text[:12], font="banner3")
                await state.leader_bot.send_message(
                    chat_id=chat_id,
                    text=f"```\n{banner[:3800]}\n```",
                    parse_mode="Markdown",
                )
                return
            except Exception:
                pass
        t   = text[:20].upper()
        bar = "▓" * (len(t) + 4)
        try:
            await state.leader_bot.send_message(
                chat_id=chat_id,
                text=f"```\n{bar}\n▓ {t} ▓\n{bar}\n```",
                parse_mode="Markdown",
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ BannerGen Error: {exc}")

    @staticmethod
    async def countdown(update: Update, n: int):
        chat_id = update.effective_chat.id
        if n > 60:
            await update.message.reply_text("❌ Max countdown is 60"); return
        msg = await state.leader_bot.send_message(chat_id=chat_id, text=f"⏳ **{n}**")
        try:
            for i in range(n - 1, -1, -1):
                await asyncio.sleep(1)
                await msg.edit_text("💥 **BOOM!** 💥" if i == 0 else f"⏳ **{i}**")
        except Exception:
            pass

    @staticmethod
    async def pfploop(update: Update):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed (pip install Pillow)"); return
        if not update.message.reply_to_message or not update.message.reply_to_message.photo:
            await update.message.reply_text("❌ Reply to a photo first!"); return
        msg = await update.message.reply_text("🔄 Preparing PFP loop...")
        try:
            file_obj = await update.message.reply_to_message.photo[-1].get_file()
            buf      = io.BytesIO()
            await file_obj.download_to_memory(buf)
            buf.seek(0)
            base_img = _Image.open(buf).convert("RGB")
            frames   = []
            for angle in [0, 90, 180, 270]:
                fb = io.BytesIO()
                base_img.rotate(angle).save(fb, format="JPEG")
                fb.seek(0)
                frames.append(fb.read())
            await msg.edit_text("🔄 **PFP LOOP STARTED!**")
        except Exception as exc:
            await msg.edit_text(f"❌ PFP Loop Error: {exc}"); return

        async def _pfp_loop():
            idx = 0
            while True:
                try:
                    await state.leader_bot.set_chat_photo(
                        chat_id=chat_id, photo=io.BytesIO(frames[idx % len(frames)])
                    )
                    idx += 1
                    await asyncio.sleep(1.5)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(3)

        state.add_group_tasks(chat_id, "pfploop", [asyncio.create_task(_pfp_loop())])

    @staticmethod
    async def purge(update: Update, n: int):
        chat_id = update.effective_chat.id
        if n > 100:
            await update.message.reply_text("❌ Max purge is 100 messages"); return
        msg_id  = update.message.message_id
        deleted = 0
        for mid in range(msg_id, msg_id - n - 2, -1):
            try:
                await state.leader_bot.delete_message(chat_id=chat_id, message_id=mid)
                deleted += 1
                await asyncio.sleep(0.05)
            except Exception:
                pass
        try:
            confirm = await state.leader_bot.send_message(
                chat_id=chat_id, text=f"🗑️ **Purged {deleted} messages**"
            )
            await asyncio.sleep(3)
            await confirm.delete()
        except Exception:
            pass

    @staticmethod
    async def pin(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the message you want to pin!"); return
        try:
            await state.leader_bot.pin_chat_message(
                chat_id=chat_id,
                message_id=update.message.reply_to_message.message_id,
                disable_notification=False,
            )
            await update.message.reply_text("📌 **Message pinned!**")
        except Exception as exc:
            await update.message.reply_text(f"❌ Pin Error: {exc}")

    @staticmethod
    async def tagall(update: Update):
        chat_id = update.effective_chat.id
        try:
            admins  = await state.leader_bot.get_chat_administrators(chat_id=chat_id)
            seen    = state.seen_users.get(chat_id, set())
            all_ids = {a.user.id for a in admins if not a.user.is_bot}
            all_ids.update(seen)
            if not all_ids:
                await update.message.reply_text("❌ No users found!"); return
            mentions = " ".join(f"[\u200b](tg://user?id={uid})" for uid in all_ids)
            await state.leader_bot.send_message(
                chat_id=chat_id,
                text=f"📢 **TAG ALL** {mentions}\n⛧ V4 SWARM ⛧",
                parse_mode="Markdown",
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ TagAll Error: {exc}")

    @staticmethod
    async def poll(update: Update, question: str):
        chat_id = update.effective_chat.id
        try:
            await state.leader_bot.send_poll(
                chat_id=chat_id,
                question=question[:300],
                options=["✅ Yes", "❌ No", "🤷 Maybe"],
                is_anonymous=False,
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ Poll Error: {exc}")

    @staticmethod
    async def roast(update: Update, target: str):
        chat_id = update.effective_chat.id
        text    = random.choice(FunEngine.ROASTS).format(t=target)
        try:
            await state.leader_bot.send_message(chat_id=chat_id, text=text)
        except Exception as exc:
            await update.message.reply_text(f"❌ Roast Error: {exc}")

    @staticmethod
    async def battle(update: Update, u1: str, u2: str):
        chat_id = update.effective_chat.id
        frames  = [
            (100, 100), (85, 100), (85, 72), (60, 72),
            (60,  45),  (38, 45),  (38, 20), (15, 20), (15, 0),
        ]

        def hp_bar(hp: int) -> str:
            filled = max(0, hp // 10)
            return "🟥" * filled + "⬛" * (10 - filled)

        msg = await state.leader_bot.send_message(
            chat_id=chat_id, text=f"⚔️ **BATTLE START!**\n\n🥊 {u1}\n🥊 {u2}"
        )
        await asyncio.sleep(1)
        for hp1, hp2 in frames:
            try:
                await msg.edit_text(
                    f"⚔️ **BATTLE IN PROGRESS** ⚔️\n\n"
                    f"👤 {u1}\n{hp_bar(hp1)} `{hp1}HP`\n\n"
                    f"👤 {u2}\n{hp_bar(hp2)} `{hp2}HP`"
                )
                await asyncio.sleep(1.2)
            except Exception:
                pass
        try:
            await msg.edit_text(
                f"🏆 **WINNER: {u1}** 🏆\n\n"
                f"👤 {u1} {hp_bar(15)} `15HP`\n"
                f"💀 {u2} {hp_bar(0)} `0HP`\n\n"
                f"☠️ {u2} HAS BEEN ELIMINATED BY V4 ☠️"
            )
        except Exception:
            pass

    @staticmethod
    async def dice(update: Update):
        chat_id = update.effective_chat.id
        try:
            dice_msg = await state.leader_bot.send_dice(chat_id=chat_id, emoji="🎲")
            value    = dice_msg.dice.value
            await asyncio.sleep(4)
            results  = {1:"💀 TERRIBLE!", 2:"😬 Bad luck.", 3:"😐 Meh.",
                        4:"😏 Not bad.",  5:"🔥 Nice!",    6:"👑 MAXIMUM! 💥"}
            await state.leader_bot.send_message(
                chat_id=chat_id,
                text=f"🎲 Rolled **{value}** — {results.get(value, '🎲')}",
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ Dice Error: {exc}")


# ==============================================================================
# ATTACK ENGINE — HACK / IMPERSONATE / FLOODNAME / MASSDM / FAKETYPING
#               / FAKEONLINE
# ==============================================================================

class AttackEngine:

    @staticmethod
    async def hack(update: Update, target: str):
        chat_id = update.effective_chat.id
        a, b, n = random.randint(0,255), random.randint(0,255), random.randint(100,9999)
        frames = [
            ("💻 INITIALIZING HACK SEQUENCE...\n"
             "┌─────────────────────────────┐\n"
             "│ [▓░░░░░░░░░░░░░░░░]   0%    │\n"
             "└─────────────────────────────┘"),
            (f"💻 LOCATING TARGET: {target}\n"
             "┌─────────────────────────────┐\n"
             "│ [▓▓▓▓░░░░░░░░░░░░]  25%    │\n"
             "│ 🌐 IP SCAN: IN PROGRESS...  │\n"
             "└─────────────────────────────┘"),
            ("💻 BYPASSING FIREWALL...\n"
             "┌─────────────────────────────┐\n"
             "│ [▓▓▓▓▓▓▓▓░░░░░░░░]  50%    │\n"
             "│ 🔓 FIREWALL: BYPASSED ✅    │\n"
             "│ 🔑 BRUTE FORCING...         │\n"
             "└─────────────────────────────┘"),
            (f"💻 EXTRACTING FILES...\n"
             "┌─────────────────────────────┐\n"
             "│ [▓▓▓▓▓▓▓▓▓▓▓▓░░░░]  75%    │\n"
             f"│ 📁 FILES FOUND: {n}         │\n"
             "│ 🔐 PASSWORD: ************   │\n"
             "└─────────────────────────────┘"),
            (f"☠️ ACCESS GRANTED — {target} HACKED ☠️\n"
             "┌─────────────────────────────┐\n"
             "│ [▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓]  100%  │\n"
             "│ 🔑 ROOT ACCESS:  YES ✅     │\n"
             "│ 📍 LOCATION:    EXPOSED     │\n"
             "│ 💾 DATA:        LEAKED      │\n"
             f"│ 🌐 IP: 192.168.{a}.{b}      │\n"
             "│ 💀 V4 SWARM WAS HERE        │\n"
             "└─────────────────────────────┘"),
        ]
        msg = await state.leader_bot.send_message(chat_id=chat_id, text=frames[0])
        for frame in frames[1:]:
            await asyncio.sleep(1.5)
            try:
                await msg.edit_text(frame)
            except Exception:
                pass

    @staticmethod
    async def impersonate(chat_id: int, target_name: str):
        IMP_TEXTS = [
            f"📩 [{target_name}]: kya hua bhai?",
            f"📩 [{target_name}]: main yahan hun",
            f"📩 [{target_name}]: mujhe kuch nahi pata 😂",
            f"📩 [{target_name}]: arey band karo yaar",
            f"📩 [{target_name}]: 💀💀💀",
            f"📩 [{target_name}]: theek hai bhai suno",
            f"📩 [{target_name}]: V4 ne mujhe pakad liya",
        ]
        async def imp_loop(bot: Bot):
            while True:
                try:
                    await bot.send_message(chat_id=chat_id, text=random.choice(IMP_TEXTS))
                    state.total_messages += 1
                    await asyncio.sleep(0.5)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(0.3)
        tasks = [asyncio.create_task(imp_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "impersonate", tasks)

    @staticmethod
    async def floodname(chat_id: int, text: str):
        idx = [0]
        def fn():
            idx[0] = (idx[0] % len(text)) + 1
            return "⌨️ " + text[:idx[0]] + "█"
        state.add_group_tasks(chat_id, "floodname", NameChangeEngine._make_tasks(chat_id, fn))

    @staticmethod
    async def massdm(update: Update, text: str):
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the target's message!"); return
        target_id = update.message.reply_to_message.from_user.id
        count     = 0
        for bot in state.all_bots():
            try:
                await bot.send_message(chat_id=target_id, text=text)
                count += 1
                await asyncio.sleep(0.1)
            except Exception:
                pass
        await update.message.reply_text(f"📨 DM sent from **{count}** bots!")

    @staticmethod
    async def faketyping(chat_id: int):
        from telegram.constants import ChatAction
        async def type_loop(bot: Bot):
            while True:
                try:
                    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
                    await asyncio.sleep(4)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(5)
        tasks = [asyncio.create_task(type_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "faketyping", tasks)

    @staticmethod
    async def fakeonline(chat_id: int):
        async def online_loop(bot: Bot):
            while True:
                try:
                    msg = await bot.send_message(chat_id=chat_id, text="\u200b")
                    await asyncio.sleep(0.3)
                    await bot.delete_message(chat_id=chat_id, message_id=msg.message_id)
                    await asyncio.sleep(110)
                except RetryAfter as exc:
                    await asyncio.sleep(float(exc.retry_after) + 0.1)
                except asyncio.CancelledError:
                    return
                except Exception:
                    await asyncio.sleep(60)
        tasks = [asyncio.create_task(online_loop(bot)) for bot in state.all_bots()]
        state.add_group_tasks(chat_id, "fakeonline", tasks)


# ==============================================================================
# SPY ENGINE — WHOIS / CHATINFO / TOPSPAMMER / BOTCHECK
# ==============================================================================

class SpyEngine:

    @staticmethod
    async def whois(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to someone's message!"); return
        user = update.message.reply_to_message.from_user
        text = (
            "👤 *WHOIS CARD*\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"📛 Name: {user.full_name}\n"
            f"🆔 ID: `{user.id}`\n"
            f"🔖 Username: @{user.username or 'none'}\n"
            f"🌐 Language: {user.language_code or 'unknown'}\n"
            f"🤖 Is Bot: {'Yes ✅' if user.is_bot else 'No'}\n"
            f"⭐ Premium: {'Yes ✅' if getattr(user, 'is_premium', False) else 'No'}\n"
            f"🔗 Profile: [tap here](tg://user?id={user.id})\n"
            "━━━━━━━━━━━━━━━━━━"
        )
        await state.leader_bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown")

    @staticmethod
    async def chatinfo(update: Update):
        chat_id = update.effective_chat.id
        try:
            chat  = await state.leader_bot.get_chat(chat_id=chat_id)
            count = await state.leader_bot.get_chat_member_count(chat_id=chat_id)
            desc  = (chat.description or "—")[:100]
            text  = (
                "💬 *CHAT INFO CARD*\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"📝 Title: {chat.title or '—'}\n"
                f"🆔 ID: `{chat_id}`\n"
                f"👥 Members: {count}\n"
                f"📋 Type: {chat.type}\n"
                f"📖 Desc: {desc}\n"
                f"🔗 Invite: {chat.invite_link or '—'}\n"
                "━━━━━━━━━━━━━━━━━━"
            )
            await state.leader_bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown")
        except Exception as exc:
            await update.message.reply_text(f"❌ ChatInfo Error: {exc}")

    @staticmethod
    async def topspammer(update: Update):
        chat_id = update.effective_chat.id
        counts  = state.msg_counts.get(chat_id, {})
        if not counts:
            await update.message.reply_text("❌ No data yet! Wait for users to send messages."); return
        top    = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:5]
        medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
        lines  = ["🏆 *TOP SPAMMERS*\n━━━━━━━━━━━━━━━━━━"]
        for i, (uid, cnt) in enumerate(top):
            lines.append(f"{medals[i]} [User {uid}](tg://user?id={uid}): *{cnt} msgs*")
        lines.append("━━━━━━━━━━━━━━━━━━")
        await state.leader_bot.send_message(
            chat_id=chat_id, text="\n".join(lines), parse_mode="Markdown"
        )

    @staticmethod
    async def botcheck(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to someone!"); return
        user      = update.message.reply_to_message.from_user
        is_bot    = user.is_bot
        heuristic = "🤖 Very likely a Bot" if (user.id > 1_000_000_000 or is_bot) else "👤 Likely Human"
        verdict   = "⛔ CONFIRMED BOT" if is_bot else "✅ NOT A BOT (API)"
        text = (
            "🔍 *BOT CHECK*\n"
            "━━━━━━━━━━━━━━\n"
            f"👤 {user.full_name}\n"
            f"🆔 `{user.id}`\n"
            f"📋 API: {verdict}\n"
            f"🧠 Heuristic: {heuristic}\n"
            "━━━━━━━━━━━━━━"
        )
        await state.leader_bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown")


# ==============================================================================
# MEDIA TOOLS — QUOTE / STEALSTICKER / COLORTEXT / MEME
# ==============================================================================

class MediaTools:

    @staticmethod
    async def quote(update: Update):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed (pip install Pillow)"); return
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the message you want to quote!"); return
        msg    = update.message.reply_to_message
        txt    = (msg.text or msg.caption or "...")[:140]
        author = msg.from_user.full_name if msg.from_user else "Unknown"
        W, H   = 640, max(180, 50 + len(txt) // 35 * 28 + 80)
        img    = _Image.new("RGB", (W, H), (18, 18, 18))
        draw   = _ImageDraw.Draw(img)
        draw.rectangle([0, 0, 5, H], fill=(0, 168, 255))
        try:
            fnt  = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
            fntb = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
        except Exception:
            fnt  = _ImageFont.load_default()
            fntb = fnt
        draw.text((20, 18), f'"{txt}"', font=fnt, fill=(230, 230, 230))
        draw.text((20, H - 38), f"— {author}", font=fntb, fill=(0, 168, 255))
        draw.text((20, H - 18), "⛧ V4 ULTIMATE ⛧", font=fntb, fill=(60, 60, 60))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        await state.leader_bot.send_photo(chat_id=chat_id, photo=buf)

    @staticmethod
    async def stealsticker(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message or not update.message.reply_to_message.sticker:
            await update.message.reply_text("❌ Reply to a sticker!"); return
        sticker = update.message.reply_to_message.sticker
        try:
            file_obj = await sticker.get_file()
            buf      = io.BytesIO()
            await file_obj.download_to_memory(buf)
            bot_info  = await state.leader_bot.get_me()
            pack_name = f"v4stolen_{bot_info.username}"
            from telegram import InputSticker
            try:
                buf.seek(0)
                await state.leader_bot.add_sticker_to_set(
                    user_id=update.effective_user.id,
                    name=pack_name,
                    sticker=InputSticker(sticker=buf, emoji_list=["😈"]),
                )
                await update.message.reply_text(f"✅ Sticker stolen! t.me/addstickers/{pack_name}")
            except Exception:
                buf.seek(0)
                await state.leader_bot.create_new_sticker_set(
                    user_id=update.effective_user.id,
                    name=pack_name,
                    title="V4 Stolen Stickers",
                    stickers=[InputSticker(sticker=buf, emoji_list=["😈"])],
                    sticker_format="static",
                )
                await update.message.reply_text(f"✅ Pack created! t.me/addstickers/{pack_name}")
        except Exception as exc:
            await update.message.reply_text(f"❌ StickerSteal Error: {exc}")

    @staticmethod
    async def colortext(update: Update, hex_color: str, text: str):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed"); return
        try:
            h = hex_color.lstrip("#")
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except Exception:
            await update.message.reply_text("❌ Invalid hex. Example: .colortext FF0000 Hello"); return
        W, H = max(400, len(text) * 24 + 40), 100
        img  = _Image.new("RGB", (W, H), (12, 12, 12))
        draw = _ImageDraw.Draw(img)
        try:
            font = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 42)
        except Exception:
            font = _ImageFont.load_default()
        draw.text((20, 18), text[:40], font=font, fill=(r, g, b))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        await state.leader_bot.send_photo(chat_id=chat_id, photo=buf)

    @staticmethod
    async def meme(update: Update, top: str, bottom: str):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed"); return
        W, H = 640, 480
        img  = _Image.new("RGB", (W, H), (0, 0, 0))
        draw = _ImageDraw.Draw(img)
        try:
            font = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
        except Exception:
            font = _ImageFont.load_default()
        def outlined(txt, y, anchor="mt"):
            for ox, oy in [(-3,0),(3,0),(0,-3),(0,3),(-3,-3),(3,3),(-3,3),(3,-3)]:
                draw.text((W//2+ox, y+oy), txt.upper(), font=font, fill="black", anchor=anchor)
            draw.text((W//2, y), txt.upper(), font=font, fill="white", anchor=anchor)
        outlined(top[:30], 20, "mt")
        outlined(bottom[:30], H - 20, "mb")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        await state.leader_bot.send_photo(chat_id=chat_id, photo=buf)


# ==============================================================================
# AUTO ENGINE — SCHEDULE / REPEAT / MIRROR / WELCOME
# ==============================================================================

class AutoEngine:

    @staticmethod
    async def schedule(update: Update, delay: int, text: str):
        chat_id = update.effective_chat.id
        if delay > 3600:
            await update.message.reply_text("❌ Max delay is 3600s (1 hour)"); return
        await update.message.reply_text(f"⏰ Scheduled — will send in **{delay}s**")
        async def _send():
            await asyncio.sleep(delay)
            try:
                await state.leader_bot.send_message(chat_id=chat_id, text=f"⏰ {text}")
            except Exception:
                pass
        asyncio.create_task(_send())

    @staticmethod
    async def repeat(update: Update, n: int, text: str):
        chat_id = update.effective_chat.id
        if n > 50:
            await update.message.reply_text("❌ Max repeat is 50"); return
        for _ in range(n):
            try:
                await state.leader_bot.send_message(chat_id=chat_id, text=text)
                await asyncio.sleep(0.2)
            except Exception:
                pass

    @staticmethod
    async def setup_mirror(update: Update, dest_id: str):
        chat_id = update.effective_chat.id
        try:
            dest = int(dest_id)
        except Exception:
            await update.message.reply_text("❌ Usage: .mirror <dest_chat_id> (must be numeric)"); return
        state.mirror_relays[chat_id] = dest
        await update.message.reply_text(f"🔁 **MIRROR ACTIVE** — relaying all messages to `{dest}`")

    @staticmethod
    def stop_mirror(chat_id: int) -> bool:
        if chat_id in state.mirror_relays:
            del state.mirror_relays[chat_id]
            return True
        return False

    @staticmethod
    async def set_welcome(update: Update, text: str):
        chat_id = update.effective_chat.id
        state.welcome_msgs[chat_id] = text
        await update.message.reply_text(
            f"👋 **WELCOME MESSAGE SET!**\n"
            f"New members will see this message.\n"
            f"Tip: use {{name}} for the member's first name."
        )


# ==============================================================================
# AI ENGINE
# ==============================================================================

class AIEngine:

    @staticmethod
    async def ai(update: Update, prompt: str):
        chat_id = update.effective_chat.id
        if not HAS_REQUESTS:
            await update.message.reply_text("❌ requests not installed (pip install requests)"); return
        msg = await update.message.reply_text("🤖 Thinking...")
        try:
            url  = "https://text.pollinations.ai/" + urllib.parse.quote(prompt)
            loop = asyncio.get_event_loop()
            resp = await loop.run_in_executor(
                None, lambda: _requests.get(url, timeout=30)
            )
            answer = resp.text.strip()[:3500] or "*(empty response)*"
            await msg.edit_text(f"🤖 **V4 AI:**\n\n{answer}")
        except Exception as exc:
            await msg.edit_text(f"❌ AI Error: {exc}")

    @staticmethod
    def set_autoreply(chat_id: int, trigger: str, response: str):
        state.autoreply_rules.setdefault(chat_id, {})[trigger.lower()] = response

    @staticmethod
    def del_autoreply(chat_id: int, trigger: str) -> bool:
        rules = state.autoreply_rules.get(chat_id, {})
        if trigger.lower() in rules:
            del rules[trigger.lower()]
            return True
        return False

    @staticmethod
    def list_autoreplies(chat_id: int) -> str:
        rules = state.autoreply_rules.get(chat_id, {})
        if not rules:
            return "❌ No autoreply rules set."
        lines = ["📋 **AUTOREPLY RULES:**\n━━━━━━━━━━━━━━━━━━"]
        for trigger, response in rules.items():
            lines.append(f"• `{trigger}` → {response[:60]}")
        return "\n".join(lines)


# ==============================================================================
# SECURITY ENGINE
# ==============================================================================

class SecurityEngine:

    @staticmethod
    async def lockdown(update: Update, restore: bool = False):
        chat_id = update.effective_chat.id
        from telegram import ChatPermissions
        perms = ChatPermissions(
            can_send_messages           = restore,
            can_send_polls              = restore,
            can_send_other_messages     = restore,
            can_add_web_page_previews   = restore,
            can_change_info             = restore,
            can_invite_users            = restore,
            can_pin_messages            = restore,
        )
        try:
            await state.leader_bot.set_chat_permissions(chat_id=chat_id, permissions=perms)
            label = "🔓 UNLOCKED" if restore else "🔒 LOCKDOWN ENGAGED"
            await update.message.reply_text(
                f"🛡️ **{label}**\n"
                f"{'All members can speak again.' if restore else 'All members are now muted. Use .unlock to restore.'}"
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ Lockdown Error: {exc}")

    @staticmethod
    async def shadowban(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the target user!"); return
        target = update.message.reply_to_message.from_user
        state.shadowbanned.setdefault(chat_id, set()).add(target.id)
        await update.message.reply_text(
            f"🌑 **SHADOWBAN ACTIVE**\n"
            f"👤 {target.full_name} — their messages will be silently deleted."
        )

    @staticmethod
    async def unshadowban(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the target user!"); return
        target = update.message.reply_to_message.from_user
        state.shadowbanned.get(chat_id, set()).discard(target.id)
        await update.message.reply_text(f"✅ {target.full_name} removed from shadowban.")

    @staticmethod
    async def spamshield(update: Update, word: str):
        chat_id = update.effective_chat.id
        state.spamshield_words.setdefault(chat_id, set()).add(word.lower())
        await update.message.reply_text(f"🛡️ **SPAMSHIELD** — `{word}` is now blocked & auto-deleted!")

    @staticmethod
    async def removeshield(update: Update, word: str):
        chat_id = update.effective_chat.id
        state.spamshield_words.get(chat_id, set()).discard(word.lower())
        await update.message.reply_text(f"✅ `{word}` removed from shield.")

    @staticmethod
    async def slowmode(update: Update, seconds: int):
        chat_id = update.effective_chat.id
        try:
            await state.leader_bot.set_chat_slow_mode_delay(
                chat_id=chat_id, slow_mode_delay=seconds
            )
            await update.message.reply_text(
                f"🐢 **SLOW MODE: {seconds}s** — enemy must wait {seconds}s between messages!\n"
                f"💀 Set to 360 for maximum pain."
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ SlowMode Error: {exc}")


# ==============================================================================
# NETWORK ENGINE
# ==============================================================================

class NetworkEngine:

    @staticmethod
    async def broadcast(update: Update, text: str):
        sent, failed = 0, 0
        msg = await update.message.reply_text(f"📡 Broadcasting to {len(state.known_chats)} groups...")
        for cid in list(state.known_chats):
            try:
                await state.leader_bot.send_message(chat_id=cid, text=text)
                sent += 1
                await asyncio.sleep(0.15)
            except Exception:
                failed += 1
        await msg.edit_text(
            f"📡 **BROADCAST COMPLETE**\n"
            f"✅ Delivered: {sent}\n❌ Failed: {failed}"
        )

    @staticmethod
    async def swarmjoin(update: Update, link: str):
        joined, failed = 0, 0
        fail_reasons: list = []
        all_bots = state.all_bots()
        msg = await update.message.reply_text(
            f"🔗 Attempting join with **{len(all_bots)}** bots...\n"
            f"⏳ Link: `{link}`",
            parse_mode="Markdown"
        )

        # Normalise link — strip query params, ensure it's a proper invite
        clean_link = link.strip()

        for i, bot in enumerate(all_bots):
            bot_tag = f"@{(await bot.get_me()).username}"
            try:
                # python-telegram-bot Bot API: bots cannot self-join via invite
                # links (Telegram restriction). The closest we can do is approve
                # a pending join request if one exists, or add via chat username.
                chat_obj = None

                # Try 1: treat link as a public username / @handle
                if not clean_link.startswith("https://"):
                    username = clean_link.lstrip("@")
                    chat_obj = await bot.get_chat(username)

                # Try 2: it's a t.me/+HASH or t.me/joinchat/HASH private link
                elif "/joinchat/" in clean_link or "/+" in clean_link:
                    # Extract hash and try approveJoinRequest fallback
                    # Bots can't join private groups directly — record failure
                    raise RuntimeError(
                        "Private invite links require a human admin to add the bot manually. "
                        "Use @BotFather → Bot Settings → Allow Groups, then add the bot to the group."
                    )
                else:
                    # Public t.me/groupname link
                    slug = clean_link.rstrip("/").split("/")[-1]
                    chat_obj = await bot.get_chat(f"@{slug}")

                # If we got here we verified the chat exists but bot may not be in it
                joined += 1
                Logger.success(f"SWARMJOIN {bot_tag}: verified chat '{chat_obj.title if chat_obj else '?'}'")
                await asyncio.sleep(0.3)

            except Exception as e:
                failed += 1
                reason = str(e)[:80]
                fail_reasons.append(f"❌ {bot_tag}: {reason}")
                Logger.warn(f"SWARMJOIN {bot_tag} failed: {e}")
                await asyncio.sleep(0.2)

        lines = [
            f"{'✅' if joined else '❌'} **SWARM JOIN RESULT**\n",
            f"✅ Verified/Joined: **{joined}**",
            f"❌ Failed: **{failed}**",
        ]
        if fail_reasons:
            lines.append("\n⚠️ **Failure details:**")
            lines.extend(fail_reasons[:5])
        if failed > 0:
            lines.append(
                "\n\n💡 *Note: Telegram Bot API does NOT allow bots to self-join "
                "private groups via invite links. An admin must add each bot manually "
                "OR use a public group @username.*"
            )
        await msg.edit_text("\n".join(lines), parse_mode="Markdown")

    @staticmethod
    async def swarmadd(update: Update):
        """Send the t.me add-link for every bot so admin can add them one by one."""
        all_bots = state.all_bots()
        lines = [
            f"🔗 **SWARM ADD LINKS**  ({len(all_bots)} bots)\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👇 Forward each link to any group admin to get the bot added:\n"
        ]
        for i, bot in enumerate(all_bots, 1):
            try:
                me = await bot.get_me()
                username = me.username or str(me.id)
                is_leader = (i == 1)
                tag = "👑 LEADER" if is_leader else f"🤖 WORKER {i-1}"
                add_link   = f"https://t.me/{username}?startgroup=1"
                lines.append(f"{i}. {tag} — @{username}\n   ➕ [Add to Group]({add_link})")
            except Exception as e:
                lines.append(f"{i}. ❌ Error: {e}")

        lines.append(
            f"\n━━━━━━━━━━━━━━━━━━\n"
            f"💡 *Tap a link → choose a group → bot joins as member.*\n"
            f"⚡ After adding, use `{state.prefix}swarmscan` to verify."
        )
        await update.message.reply_text(
            "\n".join(lines),
            parse_mode="Markdown",
            disable_web_page_preview=True,
        )

    @staticmethod
    async def swarmscan(update: Update):
        chat_id = update.effective_chat.id
        chats = list(state.known_chats)
        if not chats:
            await update.message.reply_text("❌ No groups seen yet. Use bots in groups first!"); return
        lines = [f"🌐 **SWARM ACTIVE IN {len(chats)} GROUPS:**\n━━━━━━━━━━━━━━━━━━"]
        for i, cid in enumerate(chats[:20], 1):
            lines.append(f"{i}. `{cid}`")
        if len(chats) > 20:
            lines.append(f"…and {len(chats)-20} more")
        await state.leader_bot.send_message(
            chat_id=chat_id, text="\n".join(lines), parse_mode="Markdown"
        )

    @staticmethod
    async def crosspost(update: Update, ids_str: str):
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the message to crosspost!"); return
        src_msg = update.message.reply_to_message
        sent = 0
        for cid_str in ids_str.split(","):
            try:
                cid = int(cid_str.strip())
                await state.leader_bot.forward_message(
                    chat_id=cid,
                    from_chat_id=update.effective_chat.id,
                    message_id=src_msg.message_id,
                )
                sent += 1
                await asyncio.sleep(0.2)
            except Exception:
                pass
        await update.message.reply_text(f"📤 Crossposted to {sent} chats!")


# ==============================================================================
# HARASS ENGINE  (enemy pareshan karo — lag them out)
# ==============================================================================

class HarassEngine:

    @staticmethod
    async def nuke(update: Update, text: str = "☠️ V4 NUKE ☠️"):
        chat_id = update.effective_chat.id
        # Fire ALL attacks simultaneously
        await NameChangeEngine.hyper_nc(chat_id, text)
        state.reaction_spam_chats.add(chat_id)
        state.echo_chats.add(chat_id)
        state.quoteflood_chats.add(chat_id)
        # Blast all bots at once
        tasks = [
            asyncio.create_task(bot.send_message(chat_id=chat_id, text=f"☢️ **{text}** ☢️"))
            for bot in state.all_bots()
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        await AttackEngine.faketyping(chat_id)
        await update.message.reply_text(
            "☢️💣 **GOD NUKE DEPLOYED** 💣☢️\n\n"
            "⚡ NC LOOP        — ACTIVE\n"
            "⚡ BLITZ FLOOD   — ACTIVE\n"
            "⚡ FAKE TYPING   — ACTIVE\n"
            "⚡ REACTION SPAM — ACTIVE\n"
            "⚡ ECHO FLOOD    — ACTIVE\n"
            "⚡ QUOTE FLOOD   — ACTIVE\n\n"
            "💀 ENEMY IS FINISHED 💀\n"
            f"Use {state.prefix}stopnuke to deactivate."
        )

    @staticmethod
    async def stopnuke(update: Update):
        chat_id = update.effective_chat.id
        state.stop_group_tasks(chat_id)
        state.reaction_spam_chats.discard(chat_id)
        state.echo_chats.discard(chat_id)
        state.quoteflood_chats.discard(chat_id)
        await update.message.reply_text("🛑 **NUKE DEACTIVATED** — all systems offline.")

    @staticmethod
    async def blitz(update: Update, text: str, count: int = 1):
        chat_id = update.effective_chat.id
        tasks = [
            asyncio.create_task(bot.send_message(chat_id=chat_id, text=text))
            for bot in state.all_bots()
            for _ in range(count)
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        fired   = sum(1 for r in results if not isinstance(r, Exception))
        await update.message.reply_text(
            f"⚡ **BLITZ COMPLETE**\n{fired}/{len(tasks)} messages fired simultaneously!"
        )

    @staticmethod
    async def tagstorm(update: Update, mention: str, count: int = 20):
        chat_id = update.effective_chat.id
        all_b   = state.all_bots()
        per_bot = max(1, count // max(1, len(all_b)))

        async def _storm(bot: Bot):
            for _ in range(per_bot):
                try:
                    m = await bot.send_message(chat_id=chat_id, text=f"👁 {mention} 👁")
                    await asyncio.sleep(0.05)
                    await bot.delete_message(chat_id=chat_id, message_id=m.message_id)
                    await asyncio.sleep(0.1)
                except Exception:
                    pass

        await asyncio.gather(*[asyncio.create_task(_storm(b)) for b in all_b], return_exceptions=True)
        await update.message.reply_text(f"🌊 **TAG STORM DONE** — {mention} got {count} ghost pings!")

    @staticmethod
    async def void(update: Update, n: int = 50):
        chat_id = update.effective_chat.id
        msg     = await update.message.reply_text(f"🕳️ Voiding last {n} messages...")
        base_id = update.message.message_id
        tasks   = []
        for bot in state.all_bots():
            for i in range(1, n + 1):
                tid = base_id - i
                if tid > 0:
                    tasks.append(asyncio.create_task(
                        bot.delete_message(chat_id=chat_id, message_id=tid)
                    ))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        deleted = sum(1 for r in results if not isinstance(r, Exception))
        try:
            await msg.edit_text(f"🕳️ **VOID** — {deleted} messages deleted!")
        except Exception:
            pass

    @staticmethod
    async def pinflood(update: Update):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the message to pin!"); return
        mid   = update.message.reply_to_message.message_id
        tasks = [
            asyncio.create_task(
                bot.pin_chat_message(chat_id=chat_id, message_id=mid, disable_notification=True)
            )
            for bot in state.all_bots()
        ]
        await asyncio.gather(*tasks, return_exceptions=True)
        await update.message.reply_text("📌 **PIN FLOOD** — all bots pinned that message!")

    @staticmethod
    async def fwdflood(update: Update, count: int = 10):
        chat_id = update.effective_chat.id
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to the message to flood!"); return
        mid   = update.message.reply_to_message.message_id
        tasks = []
        nb    = max(1, len(state.all_bots()))
        per   = max(1, count // nb)
        for bot in state.all_bots():
            for _ in range(per):
                tasks.append(asyncio.create_task(
                    bot.forward_message(chat_id=chat_id, from_chat_id=chat_id, message_id=mid)
                ))
        await asyncio.gather(*tasks, return_exceptions=True)
        await update.message.reply_text(f"🔄 **FWD FLOOD** — {count}x forward complete!")


# ==============================================================================
# MONITOR ENGINE
# ==============================================================================

class MonitorEngine:

    @staticmethod
    async def snipe(update: Update, count: int = 5):
        chat_id = update.effective_chat.id
        cache   = state.snipe_cache.get(chat_id, {})
        entries = list(cache.values())[-count:]
        if not entries:
            await update.message.reply_text("❌ No messages cached yet!"); return
        lines = [f"🔍 **SNIPE — LAST {len(entries)} MESSAGES:**\n━━━━━━━━━━━━━━━━━━"]
        for (author, text, ts) in reversed(entries):
            lines.append(f"👤 **{author}** [{ts}]\n💬 {text[:120]}")
            lines.append("┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈")
        await state.leader_bot.send_message(
            chat_id=chat_id, text="\n".join(lines), parse_mode="Markdown"
        )

    @staticmethod
    async def watch(update: Update, keyword: str):
        chat_id  = update.effective_chat.id
        admin_id = update.effective_user.id
        state.watch_keywords.setdefault(chat_id, {})[keyword.lower()] = admin_id
        await update.message.reply_text(
            f"👁 **KEYWORD WATCH SET**\n"
            f"🔑 `{keyword}` — you'll get a DM whenever anyone says this."
        )

    @staticmethod
    async def unwatch(update: Update, keyword: str):
        chat_id = update.effective_chat.id
        state.watch_keywords.get(chat_id, {}).pop(keyword.lower(), None)
        await update.message.reply_text(f"👁 Stopped watching `{keyword}`")

    @staticmethod
    async def editsnipper(update: Update):
        chat_id = update.effective_chat.id
        if chat_id in state.editsnipe_chats:
            state.editsnipe_chats.discard(chat_id)
            await update.message.reply_text("✏️ Edit Sniper OFF")
        else:
            state.editsnipe_chats.add(chat_id)
            await update.message.reply_text(
                "✏️ **EDIT SNIPER ON**\n"
                "Anyone who edits a message will be exposed — original shown!"
            )

    @staticmethod
    async def exportlogs(update: Update):
        chat_id = update.effective_chat.id
        cache   = state.snipe_cache.get(chat_id, {})
        if not cache:
            await update.message.reply_text("❌ No cached messages to export!"); return
        lines = [f"V4 LOG EXPORT — Chat {chat_id}\n" + "=" * 40]
        for (author, text, ts) in cache.values():
            lines.append(f"[{ts}] {author}: {text}")
        buf = io.BytesIO("\n".join(lines).encode("utf-8"))
        buf.name = f"v4_logs_{chat_id}.txt"
        buf.seek(0)
        await state.leader_bot.send_document(
            chat_id=chat_id, document=buf, filename=f"v4_logs_{chat_id}.txt"
        )

    @staticmethod
    async def activitymap(update: Update):
        chat_id = update.effective_chat.id
        counts  = state.msg_counts.get(chat_id, {})
        if not counts:
            await update.message.reply_text("❌ No activity data yet!"); return
        total   = sum(counts.values())
        unique  = len(counts)
        top_uid, top_count = max(counts.items(), key=lambda x: x[1])
        await state.leader_bot.send_message(
            chat_id=chat_id,
            text=(
                "📊 **ACTIVITY REPORT**\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"💬 Total Messages: {total}\n"
                f"👥 Active Users:   {unique}\n"
                f"🏆 Most Active:    {top_count} msgs\n"
                f"🔗 [Top User Profile](tg://user?id={top_uid})\n"
                "━━━━━━━━━━━━━━━━━━"
            ),
            parse_mode="Markdown",
        )


# ==============================================================================
# GAME ENGINE
# ==============================================================================

_TRIVIA_BANK = [
    ("What is 7 × 8?", "56"),
    ("Capital of France?", "paris"),
    ("H2O is the formula for?", "water"),
    ("How many sides does a hexagon have?", "6"),
    ("Which element has symbol Au?", "gold"),
    ("What is √144?", "12"),
    ("Largest planet in our solar system?", "jupiter"),
    ("Speed of light rounded to km/s (approx)?", "300000"),
    ("Who invented the telephone?", "bell"),
    ("How many days in a leap year?", "366"),
    ("What color is the sky?", "blue"),
    ("1 + 1 = ?", "2"),
    ("Longest river in the world?", "nile"),
    ("Who wrote Romeo and Juliet?", "shakespeare"),
    ("How many bones in adult human body?", "206"),
]


class GameEngine:

    @staticmethod
    async def trivia(update: Update):
        chat_id = update.effective_chat.id
        if chat_id in state.trivia_active:
            await update.message.reply_text("⚠️ Trivia already running!"); return
        q, a = random.choice(_TRIVIA_BANK)
        state.trivia_active[chat_id] = {"answer": a, "question": q}
        msg = await state.leader_bot.send_message(
            chat_id=chat_id,
            text=(f"🧠 **TRIVIA TIME!**\n\n"
                  f"❓ {q}\n\n"
                  f"⏳ You have **15 seconds!** First correct answer wins! 🏆")
        )
        await asyncio.sleep(15)
        if chat_id in state.trivia_active:
            del state.trivia_active[chat_id]
            try:
                ans_display = a if a.isdigit() else a.capitalize()
                await msg.reply_text(f"⏰ Time's up! The answer was: **{ans_display}**")
            except Exception:
                pass

    @staticmethod
    async def roulette(update: Update):
        chat_id = update.effective_chat.id
        user    = update.effective_user
        name    = f"@{user.username}" if user.username else user.first_name
        spin    = random.randint(1, 6)
        BULLET_POS = random.randint(1, 6)
        if spin == BULLET_POS:
            result = (f"🔫 **BANG!** 💀\n"
                      f"{name} pulled the trigger and GOT SHOT!\n"
                      f"☠️ 1/6 chance and they hit it. GG.")
        else:
            result = (f"🔫 *click*\n"
                      f"{name} survived this round!\n"
                      f"😅 Lucky — {spin}/6 chance of survival today.")
        await state.leader_bot.send_message(
            chat_id=chat_id, text=result, parse_mode="Markdown"
        )

    @staticmethod
    async def scoreboard(update: Update):
        chat_id = update.effective_chat.id
        scores  = state.trivia_scores.get(chat_id, {})
        if not scores:
            await update.message.reply_text("❌ No scores yet! Play .trivia first"); return
        top    = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:5]
        medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
        lines  = ["🏆 **TRIVIA SCOREBOARD**\n━━━━━━━━━━━━━━━━━━"]
        for i, (uid, pts) in enumerate(top):
            lines.append(f"{medals[i]} [Player](tg://user?id={uid}): **{pts} pts**")
        lines.append("━━━━━━━━━━━━━━━━━━")
        await state.leader_bot.send_message(
            chat_id=chat_id, text="\n".join(lines), parse_mode="Markdown"
        )


# ==============================================================================
# CREATIVE ENGINE
# ==============================================================================

_ROT13_ENC = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    "nopqrstuvwxyzabcdefghijklmNOPQRSTUVWXYZABCDEFGHIJKLM5678901234"
)
_ROT13_DEC = str.maketrans(
    "nopqrstuvwxyzabcdefghijklmNOPQRSTUVWXYZABCDEFGHIJKLM5678901234",
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
)


class CreativeEngine:

    @staticmethod
    async def ascii_art(update: Update, text: str):
        chat_id = update.effective_chat.id
        if not HAS_FIGLET:
            await update.message.reply_text("❌ pyfiglet not installed (pip install pyfiglet)"); return
        try:
            art = _pyfiglet.figlet_format(text[:15], font="banner")
            await state.leader_bot.send_message(
                chat_id=chat_id, text=f"```\n{art[:3800]}\n```", parse_mode="Markdown"
            )
        except Exception as exc:
            await update.message.reply_text(f"❌ ASCII Error: {exc}")

    @staticmethod
    async def encrypt(update: Update, text: str):
        chat_id = update.effective_chat.id
        encoded = text.translate(_ROT13_ENC)
        await state.leader_bot.send_message(
            chat_id=chat_id,
            text=(f"🔐 **ENCRYPTED (V4 CIPHER):**\n`{encoded}`\n\n"
                  f"Use {state.prefix}decrypt <code> to decode."),
            parse_mode="Markdown",
        )

    @staticmethod
    async def decrypt(update: Update, text: str):
        chat_id = update.effective_chat.id
        decoded = text.translate(_ROT13_DEC)
        await state.leader_bot.send_message(
            chat_id=chat_id,
            text=f"🔓 **DECRYPTED:**\n{decoded}",
            parse_mode="Markdown",
        )

    @staticmethod
    async def namecard(update: Update):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed (pip install Pillow)"); return
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ Reply to a user to generate their namecard!"); return
        target = update.message.reply_to_message.from_user
        W, H   = 520, 210
        img    = _Image.new("RGB", (W, H), (13, 13, 20))
        draw   = _ImageDraw.Draw(img)
        # Gradient bar
        for i in range(H):
            alpha = int(80 * (1 - i / H))
            draw.rectangle([0, i, 4, i + 1], fill=(0, 100 + alpha, 200))
        # Glow header
        draw.rectangle([0, 0, W, 50], fill=(10, 20, 40))
        try:
            fn_big = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
            fn_sm  = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
        except Exception:
            fn_big = _ImageFont.load_default()
            fn_sm  = fn_big
        draw.text((15, 10), target.full_name[:32], font=fn_big, fill=(255, 255, 255))
        draw.text((15, 65),  f"🆔  ID:       {target.id}",                    font=fn_sm, fill=(140, 200, 255))
        draw.text((15, 88),  f"🔖  Username: @{target.username or 'none'}",    font=fn_sm, fill=(140, 200, 255))
        draw.text((15, 111), f"🤖  Bot:      {'Yes' if target.is_bot else 'No'}",         font=fn_sm, fill=(140, 200, 255))
        draw.text((15, 134), f"⭐  Premium:  {'Yes' if getattr(target,'is_premium',False) else 'No'}", font=fn_sm, fill=(140, 200, 255))
        draw.text((15, 170), "⛧ V4 ULTIMATE  —  GOD LEVEL SWARM ⛧", font=fn_sm, fill=(30, 60, 100))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        await state.leader_bot.send_photo(
            chat_id=chat_id, photo=buf, caption=f"🪪 Namecard: {target.full_name}"
        )

    @staticmethod
    async def fakechat(update: Update, user1: str, user2: str, text: str):
        chat_id = update.effective_chat.id
        if not HAS_PIL:
            await update.message.reply_text("❌ Pillow not installed (pip install Pillow)"); return
        W, H  = 520, 220
        img   = _Image.new("RGB", (W, H), (17, 27, 33))
        draw  = _ImageDraw.Draw(img)
        draw.rectangle([0, 0, W, 42], fill=(10, 20, 30))
        try:
            fn_name = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
            fn_msg  = _ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
        except Exception:
            fn_name = _ImageFont.load_default()
            fn_msg  = fn_name
        draw.text((10, 12), f"💬  {user1[:20]}  →  {user2[:20]}", font=fn_name, fill=(0, 168, 255))
        # Message bubble
        draw.rounded_rectangle([8, 50, W - 8, H - 30], radius=14, fill=(30, 43, 52))
        draw.text((18, 60),  user1[:22],  font=fn_name, fill=(100, 200, 120))
        draw.text((18, 85),  text[:60],   font=fn_msg,  fill=(215, 215, 215))
        if len(text) > 60:
            draw.text((18, 110), text[60:120], font=fn_msg, fill=(215, 215, 215))
        draw.text((W - 70, H - 45), datetime.now().strftime("%H:%M"), font=fn_name, fill=(80, 100, 110))
        draw.text((10, H - 20), "⛧ V4 ULTIMATE ⛧", font=fn_name, fill=(30, 55, 65))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        await state.leader_bot.send_photo(
            chat_id=chat_id,
            photo=buf,
            caption=f"🎭 Fake chat — {user1} to {user2}"
        )


# ==============================================================================
# ERROR HANDLER
# ==============================================================================

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    try:
        if isinstance(context.error, (TimedOut, NetworkError)):
            Logger.warn(f"Network error: {context.error}")
        elif isinstance(context.error, RetryAfter):
            Logger.warn(f"Rate limited — retry after {context.error.retry_after}s")
        elif isinstance(context.error, Conflict):
            Logger.warn("Conflict error (another instance running?)")
        else:
            Logger.error(f"Unhandled error: {context.error}")
    except Exception as exc:
        Logger.error(f"Error in error_handler: {exc}")


# ==============================================================================
# BOT STATUS MONITOR — DM owner when any bot is kicked/muted/demoted in a GC
# ==============================================================================

async def bot_status_monitor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Fires on my_chat_member updates.
    Sends a DM to the owner whenever one of our bots is:
      • kicked / banned
      • muted / restricted
      • demoted (admin rights removed)
      • left the group
    """
    try:
        cmu: ChatMemberUpdated = update.my_chat_member
        if not cmu:
            return

        chat    = cmu.chat
        old     = cmu.old_chat_member
        new     = cmu.new_chat_member
        bot_obj = new.user

        # Only care about groups / supergroups / channels
        if chat.type not in ("group", "supergroup", "channel"):
            return

        gc_name   = chat.title or str(chat.id)
        gc_id     = chat.id
        bot_name  = f"@{bot_obj.username}" if bot_obj.username else bot_obj.first_name
        actor     = cmu.from_user
        actor_str = (f"[{actor.first_name}](tg://user?id={actor.id})"
                     if actor else "Unknown")

        old_status = old.status
        new_status = new.status

        # Determine what happened
        event = None

        if new_status in ("kicked", "banned"):
            event = (
                f"🚨🔴 **BOT KICKED/BANNED!**\n\n"
                f"🤖 Bot: **{bot_name}**\n"
                f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                f"👤 Done by: {actor_str}\n"
                f"⚠️ Status: `{old_status}` → `{new_status}`\n\n"
                f"💀 Bot has been removed from this group!"
            )
        elif new_status == "left":
            event = (
                f"⚠️🚪 **BOT LEFT GROUP!**\n\n"
                f"🤖 Bot: **{bot_name}**\n"
                f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                f"👤 Done by: {actor_str}\n\n"
                f"🔕 Bot was removed or left the group."
            )
        elif new_status == "restricted":
            # Check if muted (can_send_messages = False)
            can_send = getattr(new, "can_send_messages", True)
            if not can_send:
                event = (
                    f"🔇🔴 **BOT MUTED/RESTRICTED!**\n\n"
                    f"🤖 Bot: **{bot_name}**\n"
                    f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                    f"👤 Done by: {actor_str}\n"
                    f"⚠️ Status: `{old_status}` → `{new_status}`\n\n"
                    f"🔇 Bot can no longer send messages in this group!"
                )
            else:
                event = (
                    f"⚙️🟡 **BOT RESTRICTED!**\n\n"
                    f"🤖 Bot: **{bot_name}**\n"
                    f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                    f"👤 Done by: {actor_str}\n"
                    f"⚠️ Permissions changed in this group!"
                )
        elif old_status == "administrator" and new_status == "member":
            event = (
                f"👑❌ **BOT DEMOTED!**\n\n"
                f"🤖 Bot: **{bot_name}**\n"
                f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                f"👤 Done by: {actor_str}\n\n"
                f"⚡ Bot's admin rights were taken away!"
            )
        elif new_status == "administrator" and old_status != "administrator":
            event = (
                f"👑✅ **BOT PROMOTED TO ADMIN!**\n\n"
                f"🤖 Bot: **{bot_name}**\n"
                f"📌 GC: **{gc_name}** (`{gc_id}`)\n"
                f"👤 Done by: {actor_str}\n\n"
                f"🚀 Bot has been given admin rights!"
            )

        if event:
            footer = (
                f"\n\n━━━━━━━━━━━━━━━━━━\n"
                f"🕐 `{datetime.now().strftime('%d/%m/%Y %H:%M:%S')}`\n"
                f"⚡ *V4 ULTIMATE SWARM Monitor*"
            )
            full_msg = event + footer

            # ── 1. Affected bot sends its OWN DM report ───────────────────────
            affected_bot = context.bot
            try:
                await affected_bot.send_message(
                    chat_id=Config.OWNER_ID,
                    text=f"🤖 *[{bot_name} SELF-REPORT]*\n\n" + full_msg,
                    parse_mode="Markdown",
                )
            except Exception as exc:
                Logger.warn(f"Affected bot DM failed ({bot_name}): {exc}")

            # ── 2. Leader bot sends its OWN DM report (if different bot) ─────
            if state.leader_bot and state.leader_bot.id != affected_bot.id:
                try:
                    await state.leader_bot.send_message(
                        chat_id=Config.OWNER_ID,
                        text=f"👑 *[LEADER REPORT]*\n\n" + full_msg,
                        parse_mode="Markdown",
                    )
                except Exception as exc:
                    Logger.warn(f"Leader DM failed: {exc}")

    except Exception as exc:
        Logger.warn(f"bot_status_monitor error: {exc}")


# ==============================================================================
# BOOTSTRAPPER
# ==============================================================================

class V4Bootstrapper:

    @staticmethod
    async def start():
        os.system("cls" if os.name == "nt" else "clear")
        print(f"""
\033[1m\033[96m
╔═══════════════════════════════════════════════════════════════════════════════╗
║                                                                               ║
║     ██████╗ ██╗  ██╗    ██╗   ██╗███████╗                                    ║
║     ██╔══██╗██║  ██║    ██║   ██║██╔════╝                                    ║
║     ██████╔╝███████║    ██║   ██║█████╗                                      ║
║     ██╔══██╗╚════██║    ╚██╗ ██╔╝██╔══╝                                      ║
║     ██║  ██║     ██║     ╚████╔╝ ███████╗                                    ║
║     ╚═╝  ╚═╝     ╚═╝      ╚═══╝  ╚══════╝                                    ║
║                                                                               ║
║                   ⛧ 𝘹𝘋𝘳𝘢𝘨𝘰𝘯 ⛧   ♱ V4 UʟᴛɪᴍᴀᴛE ♱                   ║
║                                                                               ║
║                      📡 PERMANENTLY ONLINE MODE ACTIVE 📡                     ║
║                                                                               ║
╚═══════════════════════════════════════════════════════════════════════════════╝
\033[0m""")

        # ── BOT TOKENS ────────────────────────────────────────────────────────
        # First token  = LEADER  (responds to commands)
        # Rest tokens  = WORKERS (do the actual work)
        TOKENS = [
    "8695023962:AAHzJPmh96Q_je_JYpeb3v2y-bTjtUTyR7o",  # LEADER
    "8697673604:AAHI1ccNo_JUpXbjNoEDU25j1qKv8GRaEx8",  # WORKER 1
    "8771736333:AAGOdrTxVpX68gBAG9se2fZvhJgvT_8qWHA",  # WORKER 2
    "8796905442:AAGP7JRvtnSxsRZU_1O0bq1iL4AaJG8vP0I",  # WORKER 3
    "8046400321:AAG2v3eqYQl0Ads2UzoZyprC6TZY6NrVBSg",  # WORKER 4
    "8052555521:AAGMeVW0TBsuBfElolP7T1inEefrqY2tvU0",  # WORKER 5
    "7658620174:AAERw8Y-puJpvRKmkYzXA1ea4-AWb2JBPkU",  # WORKER 6
    "7608788564:AAF-txZtA4ny0ty6Zxc74LEC833Uf8DFpws",  # WORKER 7
    "7690614819:AAFjigno4CtOd64QxNHRXBhXSdvIdRBgiNQ",  # WORKER 8
    "7705634958:AAHCp7Jqbyzmq81WYhOteG3h1ynBq-lmsDQ",  # WORKER 9
    "7629726154:AAEuMXalOgQyUjU-4euqcRJn9fdum9gA7gQ",  # WORKER 10
    "8643011286:AAHQdKWJfNxr0dYzljZ4mSG91ttlKQ7dDMk",  # WORKER 11
    "8809463775:AAGBVnnFWn1CGQkgrBE9oFWlpuvQqbUVzqo" # WORKER 12
]

        if not TOKENS:
            Logger.error("ADD YOUR BOT TOKENS IN THE TOKENS LIST!")
            return False

        # ── LEADER BOT ────────────────────────────────────────────────────────
        try:
            state.leader_app = Application.builder().token(TOKENS[0]).build()
            state.leader_app.add_error_handler(error_handler)
            state.leader_app.add_handler(
                MessageHandler(filters.TEXT & (~filters.COMMAND), handle_command)
            )
            state.leader_app.add_handler(
                MessageHandler(filters.ALL & (~filters.COMMAND), autoreact_handler)
            )
            state.leader_app.add_handler(
                MessageHandler(filters.UpdateType.EDITED_MESSAGE, edit_handler)
            )
            state.leader_app.add_handler(
                ChatMemberHandler(bot_status_monitor, ChatMemberHandler.MY_CHAT_MEMBER)
            )
            # store the actual Bot object (not User)
            state.leader_bot = state.leader_app.bot
            me = await state.leader_bot.get_me()
            Logger.success(f"LEADER BOT: @{me.username}")
        except Exception as exc:
            Logger.error(f"LEADER BOT FAILED: {exc}")
            return False

        # ── WORKER BOTS ───────────────────────────────────────────────────────
        for i, token in enumerate(TOKENS[1:], 1):
            try:
                app = Application.builder().token(token).build()
                # Register bot-status monitor so worker kicks/mutes/demotions
                # also get reported to the owner DM
                app.add_handler(
                    ChatMemberHandler(bot_status_monitor, ChatMemberHandler.MY_CHAT_MEMBER)
                )
                # store the actual Bot object
                bot = app.bot
                me  = await bot.get_me()   # caches id/username on bot internally
                state.worker_bots.append(bot)
                state.worker_apps.append(app)
                Logger.success(f"WORKER {i:2d}: @{me.username}")
            except Exception as exc:
                Logger.error(f"WORKER {i} FAILED: {exc}")

        Logger.banner(f"✅ V4 ONLINE  |  1 LEADER + {len(state.worker_bots)} WORKERS")
        Logger.info(f"Command prefix: '{state.prefix}'")

        # ── START ALL APPS ────────────────────────────────────────────────────
        try:
            await state.leader_app.initialize()
            await state.leader_app.start()
            # CRITICAL: must request my_chat_member explicitly or Telegram
            # never delivers kick/mute/demote events to the bot.
            _allowed = [
                "message", "edited_message",
                "my_chat_member", "chat_member",
            ]
            leader_poll = asyncio.create_task(
                state.leader_app.updater.start_polling(
                    drop_pending_updates=True,
                    allowed_updates=_allowed,
                )
            )

            worker_polls = []
            for app in state.worker_apps:
                await app.initialize()
                await app.start()
                worker_polls.append(asyncio.create_task(
                    app.updater.start_polling(
                        drop_pending_updates=True,
                        allowed_updates=_allowed,
                    )
                ))

            hb_task = asyncio.create_task(heartbeat_monitor())
            await asyncio.gather(leader_poll, *worker_polls, hb_task)

        except asyncio.CancelledError:
            Logger.warn("Bot tasks cancelled")
        except Exception as exc:
            Logger.error(f"Runtime error: {exc}")

        return True


# ==============================================================================
# SIGNAL HANDLER
# ==============================================================================

def signal_handler(sig, frame):
    Logger.warn("🛑 V4 SHUTTING DOWN...")
    state.stop_all_tasks()
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)


# ==============================================================================
# MAIN WITH AUTO-RESTART
# ==============================================================================

async def main():
    while True:
        try:
            success = await V4Bootstrapper.start()
            if success:
                break
            else:
                Logger.error("Failed to start V4. Retrying in 10 seconds...")
                await asyncio.sleep(10)
        except asyncio.CancelledError:
            break
        except KeyboardInterrupt:
            break
        except Exception as exc:
            Logger.error(f"Fatal error: {exc}")
            Logger.info("Restarting in 10 seconds...")
            await asyncio.sleep(10)


if __name__ == "__main__":
    try:
        if platform.system() != "Windows":
            try:
                import uvloop
                asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
                Logger.info("uvloop enabled")
            except ImportError:
                pass
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"FATAL ERROR: {exc}")
        traceback.print_exc()
