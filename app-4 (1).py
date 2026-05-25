#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ELMODMEN VPS - لوحة تحكم متكاملة v9.0
Mobile-first redesign with unified file manager
"""
import os, sys, json, time, shutil, signal, hashlib, zipfile, tarfile
import psutil, socket, threading, subprocess, schedule, glob, re, mimetypes
from datetime import datetime, timedelta
from pathlib import Path
from functools import wraps
from collections import deque

from flask import (Flask, render_template_string, request, jsonify,
    session, redirect, url_for, send_file, Response)
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge
import requests as http_requests

# ═══════════════════════════════════════════
#  CONFIGURATION
# ═══════════════════════════════════════════
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
DATA_DIR    = os.path.join(BASE_DIR, "data")
USERS_DIR   = os.path.join(DATA_DIR, "users")
BACKUPS_DIR = os.path.join(DATA_DIR, "backups")
LOGS_DIR    = os.path.join(DATA_DIR, "logs")
CONFIGS_DIR = os.path.join(DATA_DIR, "configs")
UPLOADS_TEMP= os.path.join(DATA_DIR, "temp")

for d in [DATA_DIR, USERS_DIR, BACKUPS_DIR, LOGS_DIR, CONFIGS_DIR, UPLOADS_TEMP]:
    os.makedirs(d, exist_ok=True)

OWNER_CONFIG_FILE = os.path.join(CONFIGS_DIR, "owner_config.json")
BOT_CONFIG_FILE   = os.path.join(CONFIGS_DIR, "bot_config.json")
AI_CONFIG_FILE    = os.path.join(CONFIGS_DIR, "ai_config.json")
USERS_CONFIG_FILE = os.path.join(CONFIGS_DIR, "users.json")
SCHEDULER_FILE    = os.path.join(CONFIGS_DIR, "scheduler.json")
PORTS_FILE        = os.path.join(CONFIGS_DIR, "ports.json")
RUN_CONFIG_FILE   = os.path.join(CONFIGS_DIR, "run_config.json")

MAX_UPLOAD_SIZE = 250 * 1024 * 1024
ALLOWED_EXTENSIONS = {
    'py','js','php','html','htm','css','txt','json','yaml','yml',
    'md','sh','bash','env','cfg','conf','ini','xml','csv',
    'zip','tar','gz','rar','7z','png','jpg','jpeg','gif','svg',
    'mp3','mp4','wav','pdf','ts','tsx','jsx','vue','go','rs',
    'cpp','c','h','java','rb','pl','r','sql','db','sqlite'
}

DEFAULT_OWNER_CONFIG = {
    "username": "elmodmen",
    "password_hash": hashlib.sha256("mero1212#".encode()).hexdigest(),
    "display_name": "ELMODMEN",
    "email": "owner@elmodmen.vps",
    "created_at": datetime.now().isoformat(),
    "theme": "dark",
    "language": "ar"
}

DEFAULT_BOT_CONFIG = {
    "token": "",
    "enabled": False,
    "admin_ids": [],
    "welcome_message": "مرحباً بك في بوت ELMODMEN VPS!",
    "status": "stopped"
}

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
AI_MODELS = {
    "chat":    {"key":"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","model":"openai/gpt-oss-20b","temp":1.0,"top_p":1.0,"max_tokens":4096,"name":"GPT-OSS 20B"},
    "console": {"key":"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","model":"qwen/qwen3.5-397b-a17b","temp":0.60,"top_p":0.95,"max_tokens":4096,"name":"Qwen 3.5 397B"},
    "analyze": {"key":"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","model":"minimaxai/minimax-m2.7","temp":1.0,"top_p":0.95,"max_tokens":4096,"name":"MiniMax M2.7"},
    "file":    {"key":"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","model":"google/gemma-4-31b-it","temp":1.0,"top_p":0.95,"max_tokens":4096,"name":"Gemma 4 31B"},
    "deps":    {"key":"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","model":"qwen/qwen3.5-397b-a17b","temp":0.60,"top_p":0.95,"max_tokens":2048,"name":"Qwen 3.5 397B"}
}

AI_SYSTEM_PROMPT = """أنت مساعد ذكي متخصص في لوحة تحكم ELMODMEN VPS.
لديك معرفة كاملة بجميع ميزات اللوحة وإدارة الخوادم والبرمجة.
أجب باللغة العربية ما لم يطلب المستخدم غير ذلك."""

DEFAULT_AI_CONFIG = {
    "base_url": NVIDIA_BASE_URL,
    "api_key": AI_MODELS["chat"]["key"],
    "model": AI_MODELS["chat"]["model"],
    "enabled": True,
    "system_prompt": AI_SYSTEM_PROMPT
}

# ═══════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════
def load_config(filepath, default):
    if os.path.exists(filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    save_config(filepath, default)
    return default.copy()

def save_config(filepath, data):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_users():
    if os.path.exists(USERS_CONFIG_FILE):
        try:
            with open(USERS_CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {}

def save_users(users):
    save_config(USERS_CONFIG_FILE, users)

def get_user_dir(username):
    d = os.path.join(USERS_DIR, username)
    os.makedirs(d, exist_ok=True)
    return d

def format_size(size):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"

def get_file_icon(name, is_dir):
    if is_dir:
        return 'fa-folder'
    ext = os.path.splitext(name)[1].lower()
    icons = {
        '.py': 'fa-python', '.js': 'fa-js', '.ts': 'fa-js',
        '.html': 'fa-html5', '.htm': 'fa-html5', '.css': 'fa-css3-alt',
        '.php': 'fa-php', '.json': 'fa-code', '.xml': 'fa-code',
        '.md': 'fa-markdown', '.txt': 'fa-file-lines',
        '.sh': 'fa-terminal', '.zip': 'fa-file-zipper',
        '.tar': 'fa-file-zipper', '.gz': 'fa-file-zipper',
        '.png': 'fa-image', '.jpg': 'fa-image', '.jpeg': 'fa-image',
        '.gif': 'fa-image', '.svg': 'fa-image',
        '.mp4': 'fa-video', '.mp3': 'fa-music',
        '.pdf': 'fa-file-pdf', '.sql': 'fa-database',
        '.env': 'fa-gear', '.yml': 'fa-code', '.yaml': 'fa-code'
    }
    return icons.get(ext, 'fa-file')

def is_text_file(filepath):
    text_ext = {'.py','.js','.ts','.tsx','.jsx','.html','.htm','.css','.php','.json',
                '.xml','.yaml','.yml','.md','.txt','.sh','.bash','.env','.cfg','.conf',
                '.ini','.sql','.r','.rb','.go','.rs','.cpp','.c','.h','.java','.pl',
                '.vue','.log','.csv','.gitignore','.htaccess','.toml'}
    ext = os.path.splitext(filepath)[1].lower()
    if ext in text_ext:
        return True
    if not ext:
        try:
            with open(filepath, 'rb') as f:
                chunk = f.read(512)
            return b'\x00' not in chunk
        except:
            return False
    return False

def get_language_from_ext(filepath):
    ext_map = {
        '.py':'python','.js':'javascript','.ts':'typescript','.jsx':'javascript',
        '.tsx':'typescript','.html':'html','.htm':'html','.css':'css','.php':'php',
        '.json':'json','.xml':'xml','.yaml':'yaml','.yml':'yaml','.md':'markdown',
        '.sh':'shell','.bash':'shell','.sql':'sql','.cpp':'cpp','.c':'c','.h':'c',
        '.java':'java','.go':'go','.rs':'rust','.rb':'ruby','.r':'r','.vue':'vue',
        '.toml':'toml','.ini':'ini'
    }
    return ext_map.get(os.path.splitext(filepath)[1].lower(), 'text')

def get_file_info(filepath):
    try:
        stat = os.stat(filepath)
        name = os.path.basename(filepath)
        is_dir = os.path.isdir(filepath)
        ext = os.path.splitext(name)[1].lower().lstrip('.') if not is_dir else ''
        size = stat.st_size
        modified = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
        return {
            'name': name, 'path': filepath, 'is_dir': is_dir,
            'size': format_size(size) if not is_dir else '-',
            'size_bytes': size, 'modified': modified, 'ext': ext,
            'icon': get_file_icon(name, is_dir)
        }
    except:
        return None

def safe_path(base, path):
    base = os.path.realpath(base)
    full = os.path.realpath(os.path.join(base, path.lstrip('/')))
    if not full.startswith(base):
        return None
    return full

def get_system_stats():
    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage('/')
    except:
        disk = psutil.disk_usage('C:\\')
    net = psutil.net_io_counters()
    uptime = str(timedelta(seconds=int(time.time() - psutil.boot_time())))
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
    except:
        hostname = 'unknown'
        ip = '0.0.0.0'
    return {
        'cpu_percent': cpu, 'cpu_count': psutil.cpu_count(),
        'mem_total': format_size(mem.total), 'mem_used': format_size(mem.used), 'mem_percent': mem.percent,
        'disk_total': format_size(disk.total), 'disk_used': format_size(disk.used), 'disk_percent': disk.percent,
        'net_sent': format_size(net.bytes_sent), 'net_recv': format_size(net.bytes_recv),
        'uptime': uptime, 'hostname': hostname, 'ip': ip,
        'processes': len(psutil.pids()),
        'timestamp': datetime.now().strftime('%H:%M:%S')
    }

def get_open_ports():
    ports = []
    try:
        for conn in psutil.net_connections(kind='tcp'):
            if conn.status == 'LISTEN':
                try:
                    pname = psutil.Process(conn.pid).name() if conn.pid else 'unknown'
                except:
                    pname = 'unknown'
                ports.append({
                    'port': conn.laddr.port, 'addr': conn.laddr.ip,
                    'pid': conn.pid, 'process': pname
                })
    except:
        pass
    return sorted(ports, key=lambda x: x['port'])

# ═══════════════════════════════════════════
#  FLASK APP
# ═══════════════════════════════════════════
app = Flask(__name__)

_secret_file = os.path.join(CONFIGS_DIR, '.secret_key')
def _get_or_create_secret():
    env_secret = os.environ.get('SESSION_SECRET')
    if env_secret:
        return env_secret
    if os.path.exists(_secret_file):
        with open(_secret_file, 'r') as f:
            return f.read().strip()
    key = os.urandom(32).hex()
    os.makedirs(CONFIGS_DIR, exist_ok=True)
    with open(_secret_file, 'w') as f:
        f.write(key)
    return key

app.secret_key = _get_or_create_secret()
app.config['MAX_CONTENT_LENGTH'] = MAX_UPLOAD_SIZE
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# ═══════════════════════════════════════════
#  GLOBAL STATE
# ═══════════════════════════════════════════
running_processes = {}
bot_process = None
bot_process_lock = threading.Lock()
scheduler_thread = None
chat_histories = {}
console_outputs = {}
file_watcher_threads = {}
cloudflare_process = None
cloudflare_url = None

# ═══════════════════════════════════════════
#  AUTH DECORATORS
# ═══════════════════════════════════════════
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def owner_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        owner_cfg = load_config(OWNER_CONFIG_FILE, DEFAULT_OWNER_CONFIG)
        if session['username'] != owner_cfg['username']:
            return jsonify({'error': 'غير مصرح'}), 403
        return f(*args, **kwargs)
    return decorated

def is_owner():
    if 'username' not in session:
        return False
    owner_cfg = load_config(OWNER_CONFIG_FILE, DEFAULT_OWNER_CONFIG)
    return session['username'] == owner_cfg['username']

def get_current_user_dir():
    if 'username' not in session:
        return None
    if is_owner():
        return USERS_DIR
    return get_user_dir(session['username'])

# ═══════════════════════════════════════════
#  AI FUNCTIONS
# ═══════════════════════════════════════════
def ai_call(messages, model_type="chat", retries=3):
    cfg = AI_MODELS.get(model_type, AI_MODELS["chat"])
    headers = {"Authorization": f"Bearer {cfg['key']}", "Content-Type": "application/json"}
    payload = {
        "model": cfg["model"], "messages": messages,
        "temperature": cfg["temp"], "top_p": cfg["top_p"],
        "max_tokens": cfg["max_tokens"], "stream": False
    }
    for attempt in range(retries):
        try:
            r = http_requests.post(
                f"{NVIDIA_BASE_URL}/chat/completions",
                headers=headers, json=payload, timeout=90
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            elif r.status_code == 502 and attempt < retries - 1:
                time.sleep((attempt + 1) * 3)
                continue
            else:
                return f"⚠️ خطأ {r.status_code}: جرب مرة أخرى"
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2)
            else:
                return f"⚠️ خطأ في الاتصال: {str(e)[:120]}"
    return "⚠️ فشلت كل المحاولات"

def analyze_file_with_ai(content, filename):
    ext = os.path.splitext(filename)[1].lower()
    lang_map = {'.py': 'Python', '.js': 'JavaScript', '.php': 'PHP', '.html': 'HTML'}
    lang = lang_map.get(ext, 'Unknown')
    messages = [
        {"role": "system", "content": AI_SYSTEM_PROMPT},
        {"role": "user", "content": f"حلل هذا الملف ({filename}) المكتوب بـ {lang}:\n\n```{lang.lower()}\n{content[:3000]}\n```\n\nأخبرني:\n1. المكتبات/الحزم المطلوبة\n2. الأخطاء المحتملة\n3. طريقة التشغيل\n4. نصائح للتحسين"}
    ]
    return ai_call(messages, model_type="file")

def analyze_console_with_ai(output_text):
    messages = [
        {"role": "system", "content": "أنت خبير في تحليل أخطاء الكونسول. حلل الخطأ وأعطِ الحل باللغة العربية."},
        {"role": "user", "content": f"حلل هذا الخطأ:\n\n```\n{output_text[-2000:]}\n```"}
    ]
    return ai_call(messages, model_type="console")

def discover_deps_with_ai(project_files_info):
    messages = [
        {"role": "system", "content": "أنت خبير في البرمجة وإدارة المكتبات. أجب باللغة العربية."},
        {"role": "user", "content": f"""حلل هذا المشروع واكتشف المكتبات المطلوبة:\n\n{project_files_info}\n\nأجب بهذا التنسيق:\n\n## اسم ملف المكتبات\n[الاسم]\n\n## المكتبات المطلوبة\n[القائمة]\n\n## محتوى الملف\n```\n[المحتوى]\n```\n\n## أوامر التثبيت\n```bash\n[الأوامر]\n```\n\n## خطوات التشغيل\n[الخطوات]\n\n## ملاحظات\n[ملاحظات]"""}
    ]
    return ai_call(messages, model_type="deps")

# ═══════════════════════════════════════════
#  PROCESS MANAGEMENT
# ═══════════════════════════════════════════
def run_process(command, cwd=None, env=None, process_id=None, term_id="main"):
    if process_id is None:
        process_id = f"proc_{int(time.time()*1000)}"
    console_outputs[process_id] = deque(maxlen=2000)
    try:
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        proc = subprocess.Popen(
            command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE, cwd=cwd, env=full_env, text=True,
            encoding='utf-8', errors='replace', bufsize=1
        )
        running_processes[process_id] = {
            'process': proc,
            'name': command[:50] if isinstance(command, str) else str(command)[:50],
            'user': session.get('username', 'system') if hasattr(session, 'get') else 'system',
            'started': datetime.now().isoformat(),
            'pid': proc.pid,
            'cwd': cwd or os.getcwd(),
            'term_id': term_id
        }
        def read_output():
            try:
                for line in proc.stdout:
                    line = line.rstrip('\n')
                    console_outputs[process_id].append(line)
                    socketio.emit('console_output', {
                        'process_id': process_id, 'line': line,
                        'type': 'stdout', 'term_id': term_id
                    })
                proc.wait()
                exit_code = proc.returncode
                msg = f"\n[Process exited with code {exit_code}]"
                console_outputs[process_id].append(msg)
                socketio.emit('console_output', {
                    'process_id': process_id, 'line': msg,
                    'type': 'exit', 'exit_code': exit_code, 'term_id': term_id
                })
                if process_id in running_processes:
                    del running_processes[process_id]
                socketio.emit('process_ended', {
                    'process_id': process_id, 'exit_code': exit_code, 'term_id': term_id
                })
            except Exception as e:
                socketio.emit('console_output', {
                    'process_id': process_id,
                    'line': f"[Error: {str(e)}]",
                    'type': 'error', 'term_id': term_id
                })
        t = threading.Thread(target=read_output, daemon=True)
        t.start()
        return process_id, proc.pid
    except Exception as e:
        socketio.emit('console_output', {
            'process_id': process_id,
            'line': f"[Failed: {str(e)}]",
            'type': 'error', 'term_id': term_id
        })
        return process_id, None

# ═══════════════════════════════════════════
#  BOT MANAGEMENT
# ═══════════════════════════════════════════
def start_bot_process():
    global bot_process
    with bot_process_lock:
        if bot_process and bot_process.poll() is None:
            return False, "البوت يعمل بالفعل"
        bot_script = os.path.join(BASE_DIR, "main.py")
        if not os.path.exists(bot_script):
            return False, "ملف main.py غير موجود"
        try:
            bot_process = subprocess.Popen(
                [sys.executable, bot_script], cwd=BASE_DIR,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace'
            )
            def read_bot_output():
                for line in bot_process.stdout:
                    socketio.emit('bot_log', {'line': line.rstrip('\n')})
            threading.Thread(target=read_bot_output, daemon=True).start()
            bot_cfg = load_config(BOT_CONFIG_FILE, DEFAULT_BOT_CONFIG)
            bot_cfg['status'] = 'running'
            save_config(BOT_CONFIG_FILE, bot_cfg)
            return True, f"البوت بدأ (PID: {bot_process.pid})"
        except Exception as e:
            return False, f"فشل: {str(e)}"

def stop_bot_process():
    global bot_process
    with bot_process_lock:
        if bot_process and bot_process.poll() is None:
            try:
                bot_process.terminate()
                try:
                    bot_process.wait(timeout=5)
                except:
                    bot_process.kill()
                bot_cfg = load_config(BOT_CONFIG_FILE, DEFAULT_BOT_CONFIG)
                bot_cfg['status'] = 'stopped'
                save_config(BOT_CONFIG_FILE, bot_cfg)
                return True, "تم إيقاف البوت"
            except Exception as e:
                return False, f"فشل: {str(e)}"
        return False, "البوت متوقف بالفعل"

def get_bot_status():
    global bot_process
    if bot_process and bot_process.poll() is None:
        return 'running', bot_process.pid
    return 'stopped', None

# ═══════════════════════════════════════════
#  BACKUP & DEPS
# ═══════════════════════════════════════════
def create_backup(username=None):
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_name = f"backup_{username or 'all'}_{timestamp}.zip"
    backup_path = os.path.join(BACKUPS_DIR, backup_name)
    try:
        with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            if username:
                user_dir = get_user_dir(username)
                for root, dirs, files in os.walk(user_dir):
                    for file in files:
                        fp = os.path.join(root, file)
                        zf.write(fp, os.path.relpath(fp, USERS_DIR))
            else:
                for root, dirs, files in os.walk(USERS_DIR):
                    for file in files:
                        fp = os.path.join(root, file)
                        zf.write(fp, os.path.relpath(fp, BASE_DIR))
                for cfg_file in os.listdir(CONFIGS_DIR):
                    fp = os.path.join(CONFIGS_DIR, cfg_file)
                    if os.path.isfile(fp):
                        zf.write(fp, os.path.join('configs', cfg_file))
        return True, backup_name, format_size(os.path.getsize(backup_path))
    except Exception as e:
        return False, None, str(e)

def check_deps_files(directory):
    found = []
    checks = [
        ('requirements.txt', 'python', 'pip install -r requirements.txt'),
        ('package.json', 'nodejs', 'npm install'),
        ('composer.json', 'php', 'composer install'),
        ('Pipfile', 'python', 'pipenv install'),
        ('pyproject.toml', 'python', 'pip install -e .'),
        ('yarn.lock', 'nodejs', 'yarn install'),
        ('go.mod', 'go', 'go mod download'),
    ]
    for fname, lang, cmd in checks:
        fp = os.path.join(directory, fname)
        if os.path.exists(fp):
            found.append({'file': fname, 'lang': lang, 'cmd': cmd, 'path': fp})
    return found

# ═══════════════════════════════════════════
#  SCHEDULER
# ═══════════════════════════════════════════
def load_scheduled_jobs():
    return load_config(SCHEDULER_FILE, {"jobs": []})

def save_scheduled_jobs(data):
    save_config(SCHEDULER_FILE, data)

def run_scheduler():
    while True:
        schedule.run_pending()
        time.sleep(1)

def setup_scheduler():
    global scheduler_thread
    jobs_data = load_scheduled_jobs()
    for job in jobs_data.get('jobs', []):
        if job.get('enabled', True):
            try:
                cmd = job['command']
                interval_type = job.get('interval_type', 'minutes')
                interval_val = job.get('interval_value', 5)
                cwd = job.get('cwd', BASE_DIR)
                def make_job_fn(c, d):
                    def fn():
                        run_process(c, cwd=d, process_id=f"sched_{int(time.time())}")
                    return fn
                job_fn = make_job_fn(cmd, cwd)
                if interval_type == 'minutes':
                    schedule.every(int(interval_val)).minutes.do(job_fn)
                elif interval_type == 'hours':
                    schedule.every(int(interval_val)).hours.do(job_fn)
                elif interval_type == 'days':
                    schedule.every(int(interval_val)).days.do(job_fn)
                elif interval_type == 'seconds':
                    schedule.every(int(interval_val)).seconds.do(job_fn)
            except Exception as e:
                print(f"Scheduler error: {e}")
    if scheduler_thread is None or not scheduler_thread.is_alive():
        scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
        scheduler_thread.start()

# ═══════════════════════════════════════════
#  CLOUDFLARE
# ═══════════════════════════════════════════
def start_cloudflare_tunnel(port, token=None):
    global cloudflare_process, cloudflare_url
    try:
        cmd = f"cloudflared tunnel --url http://localhost:{port}"
        if token:
            cmd = f"cloudflared tunnel run --token {token}"
        cloudflare_process = subprocess.Popen(
            cmd.split(), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True
        )
        def read_cf():
            global cloudflare_url
            for line in cloudflare_process.stdout:
                if 'trycloudflare.com' in line or '.cfargotunnel.com' in line:
                    urls = re.findall(r'https?://[^\s]+', line)
                    if urls:
                        cloudflare_url = urls[0]
                        socketio.emit('cloudflare_url', {'url': cloudflare_url})
        threading.Thread(target=read_cf, daemon=True).start()
        return True, "جارٍ إنشاء نفق Cloudflare..."
    except Exception as e:
        return False, f"فشل: {str(e)}"

PROFILE_IMAGE_URL = "https://k.top4top.io/p_3785nf0ym1.jpg"

# ═══════════════════════════════════════════
#  LOGIN TEMPLATE
# ═══════════════════════════════════════════
LOGIN_TEMPLATE = '''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>ELMODMEN VPS — تسجيل الدخول</title>
<link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&display=swap" rel="stylesheet">
<link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Tajawal',sans-serif;background:#0a0e17;min-height:100vh;display:flex;align-items:center;justify-content:center;overflow:hidden}
.bg-anim{position:fixed;inset:0;z-index:0}
.bg-anim span{position:absolute;border-radius:50%;animation:float 15s infinite;opacity:.06}
.bg-anim span:nth-child(1){width:300px;height:300px;background:#4f8ef7;top:10%;left:20%;animation-delay:0s}
.bg-anim span:nth-child(2){width:200px;height:200px;background:#8b5cf6;top:60%;right:15%;animation-delay:3s}
.bg-anim span:nth-child(3){width:250px;height:250px;background:#10d876;bottom:10%;left:50%;animation-delay:6s}
@keyframes float{0%,100%{transform:translate(0,0) scale(1)}25%{transform:translate(30px,-40px) scale(1.1)}50%{transform:translate(-20px,30px) scale(.9)}75%{transform:translate(40px,20px) scale(1.05)}}
.login-card{position:relative;z-index:1;width:92%;max-width:400px;background:rgba(22,27,39,.92);border:1px solid rgba(45,58,82,.6);border-radius:20px;padding:36px 28px;backdrop-filter:blur(20px);box-shadow:0 20px 60px rgba(0,0,0,.5)}
.login-logo{width:90px;height:90px;margin:0 auto 16px;border-radius:50%;overflow:hidden;display:flex;align-items:center;justify-content:center;box-shadow:0 8px 28px rgba(79,142,247,.45);border:3px solid rgba(79,142,247,.5);background:#161f31}
.login-logo img{width:100%;height:100%;object-fit:cover;border-radius:50%}
.login-title{text-align:center;font-size:22px;font-weight:800;color:#e2e8f0;margin-bottom:4px}
.login-sub{text-align:center;font-size:13px;color:#64748b;margin-bottom:28px}
.form-group{margin-bottom:18px}
.form-label{display:block;font-size:13px;color:#94a3b8;margin-bottom:6px;font-weight:500}
.input-wrap{position:relative}
.input-wrap i{position:absolute;right:12px;top:50%;transform:translateY(-50%);color:#64748b;font-size:14px}
.form-input{width:100%;padding:12px 14px 12px 40px;background:rgba(30,37,53,.8);border:1px solid #2d3a52;border-radius:10px;color:#e2e8f0;font-family:'Tajawal',sans-serif;font-size:14px;outline:none;transition:border-color .2s}
.form-input:focus{border-color:#4f8ef7}
.login-btn{width:100%;padding:13px;background:linear-gradient(135deg,#4f8ef7,#8b5cf6);border:none;border-radius:10px;color:white;font-family:'Tajawal',sans-serif;font-size:15px;font-weight:700;cursor:pointer;transition:transform .15s,box-shadow .15s;margin-top:6px}
.login-btn:hover{transform:translateY(-1px);box-shadow:0 6px 20px rgba(79,142,247,.35)}
.login-btn:active{transform:scale(.98)}
.error-msg{background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.3);color:#f87171;padding:10px 14px;border-radius:8px;font-size:13px;margin-bottom:16px;text-align:center}
.login-footer{text-align:center;margin-top:22px;font-size:11px;color:#475569}
</style>
</head>
<body>
<div class="bg-anim"><span></span><span></span><span></span></div>
<div class="login-card">
  <div class="login-logo"><img src="''' + PROFILE_IMAGE_URL + '''" alt="ELMODMEN" onerror="this.parentNode.innerHTML='<i class=\\'fas fa-server\\' style=\\'font-size:32px;color:#4f8ef7\\'></i>'"></div>
  <h1 class="login-title">ELMODMEN VPS</h1>
  <p class="login-sub">لوحة تحكم متكاملة</p>
  {% if error %}<div class="error-msg"><i class="fas fa-exclamation-circle"></i> {{ error }}</div>{% endif %}
  <form method="POST">
    <div class="form-group">
      <label class="form-label">اسم المستخدم</label>
      <div class="input-wrap">
        <i class="fas fa-user"></i>
        <input type="text" name="username" class="form-input" placeholder="أدخل اسم المستخدم" required autofocus>
      </div>
    </div>
    <div class="form-group">
      <label class="form-label">كلمة المرور</label>
      <div class="input-wrap">
        <i class="fas fa-lock"></i>
        <input type="password" name="password" class="form-input" placeholder="أدخل كلمة المرور" required>
      </div>
    </div>
    <button type="submit" class="login-btn"><i class="fas fa-sign-in-alt"></i> دخول</button>
  </form>
  <div class="login-footer">ELMODMEN VPS Panel v9.0</div>
</div>
</body>
</html>'''

# ═══════════════════════════════════════════
#  MAIN TEMPLATE — v9.0 Mobile-First
# ═══════════════════════════════════════════
MAIN_TEMPLATE = '''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>ELMODMEN VPS Panel</title>
<link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@300;400;500;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.2/socket.io.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.44.0/min/vs/loader.min.js"></script>
<style>
/* ═══════════════════════════════════════
   CSS VARIABLES
═══════════════════════════════════════ */
:root{
--bg-primary:#0a0e17;--bg-secondary:#111827;--bg-card:#161f31;--bg-hover:#1e293b;
--accent:#4f8ef7;--accent2:#8b5cf6;--green:#10d876;--orange:#f97316;--red:#ef4444;--cyan:#06b6d4;--yellow:#eab308;
--text:#e2e8f0;--text2:#94a3b8;--text3:#64748b;
--border:#1e293b;--border2:#2d3a52;
--font:'Tajawal',sans-serif;--mono:'JetBrains Mono',monospace;
--radius:10px;--safe-bottom:env(safe-area-inset-bottom,0px);
}
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;overflow:hidden}
body{font-family:var(--font);background:var(--bg-primary);color:var(--text);font-size:14px;-webkit-tap-highlight-color:transparent}
::-webkit-scrollbar{width:4px;height:4px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--border2);border-radius:4px}
input,textarea,select,button{font-family:var(--font)}
a{color:var(--accent);text-decoration:none}

/* ═══════════════════════════════════════
   LAYOUT
═══════════════════════════════════════ */
.app{display:flex;flex-direction:column;height:100vh;height:100dvh}

/* ── TOP BAR ── */
.topbar{
  display:flex;align-items:center;gap:10px;
  height:50px;padding:0 14px;
  background:var(--bg-secondary);
  border-bottom:1px solid var(--border);
  flex-shrink:0;z-index:100;
}
.topbar-logo{width:34px;height:34px;border-radius:50%;overflow:hidden;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 8px rgba(79,142,247,.4);border:2px solid rgba(79,142,247,.4);flex-shrink:0;background:#161f31}
.topbar-logo img{width:100%;height:100%;object-fit:cover}
.topbar-title{font-size:14px;font-weight:800;white-space:nowrap}
.topbar-spacer{flex:1}
.topbar-clock{font-family:var(--mono);font-size:11px;color:var(--text3)}
.topbar-status{width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 8px var(--green)}
.topbar-user{display:flex;align-items:center;gap:6px;padding:4px 10px;background:var(--bg-card);border:1px solid var(--border);border-radius:20px;cursor:pointer;font-size:12px;font-weight:600;transition:all .15s}
.topbar-user:hover{border-color:var(--accent)}
.topbar-avatar{width:24px;height:24px;background:linear-gradient(135deg,var(--accent),var(--accent2));border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:10px;color:#fff;font-weight:700}
.topbar-logout{background:none;border:1px solid var(--border);color:var(--text3);border-radius:6px;padding:5px 8px;cursor:pointer;font-size:12px;transition:all .15s}
.topbar-logout:hover{background:var(--red);color:#fff;border-color:var(--red)}

/* ── MAIN CONTENT ── */
.main{flex:1;overflow:hidden;position:relative}
.panel{display:none;height:100%;flex-direction:column;overflow:hidden}
.panel.active{display:flex}

/* ── BOTTOM NAV ── */
.bottomnav{
  display:flex;align-items:stretch;
  height:56px;
  background:var(--bg-secondary);
  border-top:1px solid var(--border);
  flex-shrink:0;z-index:100;
  padding-bottom:var(--safe-bottom);
}
.bnav-item{
  flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;
  gap:3px;cursor:pointer;color:var(--text3);font-size:10px;font-weight:500;
  transition:all .15s;border:none;background:none;position:relative;
  -webkit-tap-highlight-color:transparent;
}
.bnav-item i{font-size:18px;transition:all .2s}
.bnav-item.active{color:var(--accent)}
.bnav-item.active i{transform:scale(1.15)}
.bnav-item.active::before{content:'';position:absolute;top:0;left:25%;right:25%;height:2px;background:var(--accent);border-radius:0 0 2px 2px}
.bnav-item:active{transform:scale(.92)}
.bnav-badge{position:absolute;top:4px;right:calc(50% - 16px);width:8px;height:8px;background:var(--red);border-radius:50%;border:2px solid var(--bg-secondary)}

/* ═══════════════════════════════════════
   BUTTONS & FORMS
═══════════════════════════════════════ */
.btn{padding:8px 16px;border:none;border-radius:8px;cursor:pointer;font-size:13px;font-weight:600;transition:all .15s;display:inline-flex;align-items:center;gap:6px;white-space:nowrap;font-family:var(--font)}
.btn:active{transform:scale(.95)}
.btn-p{background:var(--accent);color:#fff}.btn-p:hover{background:#3d7de8}
.btn-g{background:var(--green);color:#0a0f1a}.btn-g:hover{background:#0ec26a}
.btn-r{background:var(--red);color:#fff}.btn-r:hover{background:#dc2626}
.btn-o{background:var(--orange);color:#fff}
.btn-v{background:var(--accent2);color:#fff}
.btn-s{background:var(--bg-card);color:var(--text2);border:1px solid var(--border)}.btn-s:hover{background:var(--bg-hover);color:var(--text)}
.btn-sm{padding:5px 10px;font-size:12px;border-radius:6px}
.btn-icon{width:34px;height:34px;padding:0;display:flex;align-items:center;justify-content:center;border-radius:8px}

.form-group{margin-bottom:14px}
.form-label{display:block;font-size:12px;color:var(--text2);margin-bottom:5px;font-weight:500}
.form-input{width:100%;padding:10px 12px;background:var(--bg-card);border:1px solid var(--border);border-radius:8px;color:var(--text);font-size:13px;outline:none;transition:border-color .2s}
.form-input:focus{border-color:var(--accent)}
.form-input::placeholder{color:var(--text3)}
textarea.form-input{resize:vertical;min-height:60px}
select.form-input{cursor:pointer;-webkit-appearance:none}

/* ═══════════════════════════════════════
   TOAST NOTIFICATIONS
═══════════════════════════════════════ */
.toast-container{position:fixed;top:60px;left:50%;transform:translateX(-50%);z-index:9999;display:flex;flex-direction:column;gap:8px;pointer-events:none;width:90%;max-width:380px}
.toast{pointer-events:all;padding:12px 16px;border-radius:10px;font-size:13px;font-weight:500;display:flex;align-items:center;gap:10px;animation:toastIn .3s ease;backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.1);box-shadow:0 8px 24px rgba(0,0,0,.4)}
.toast.success{background:rgba(16,216,118,.15);color:var(--green);border-color:rgba(16,216,118,.3)}
.toast.error{background:rgba(239,68,68,.15);color:var(--red);border-color:rgba(239,68,68,.3)}
.toast.info{background:rgba(79,142,247,.15);color:var(--accent);border-color:rgba(79,142,247,.3)}
@keyframes toastIn{from{opacity:0;transform:translateY(-20px)}to{opacity:1;transform:translateY(0)}}
@keyframes toastOut{from{opacity:1}to{opacity:0;transform:translateY(-20px)}}

/* ═══════════════════════════════════════
   MODAL
═══════════════════════════════════════ */
.modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.7);z-index:500;display:none;align-items:center;justify-content:center;backdrop-filter:blur(4px)}
.modal-bg.show{display:flex}
.modal{background:var(--bg-card);border:1px solid var(--border2);border-radius:16px;padding:22px;width:92%;max-width:480px;max-height:85vh;overflow-y:auto;animation:modalIn .2s ease}
@keyframes modalIn{from{opacity:0;transform:scale(.92)}to{opacity:1;transform:scale(1)}}
.modal-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px}
.modal-title{font-size:15px;font-weight:700}
.modal-x{width:30px;height:30px;border:none;background:var(--bg-hover);color:var(--text3);border-radius:8px;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:14px;transition:all .15s}
.modal-x:hover{background:var(--red);color:#fff}

/* ═══════════════════════════════════════
   CARDS & STATS
═══════════════════════════════════════ */
.card{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);padding:14px}
.card-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;padding-bottom:8px;border-bottom:1px solid var(--border)}
.card-title{font-size:13px;font-weight:700;display:flex;align-items:center;gap:7px}

.stats-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;padding:12px}
.stat{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);padding:14px;display:flex;align-items:center;gap:12px;transition:border-color .2s}
.stat:active{border-color:var(--accent)}
.stat-icon{width:42px;height:42px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:17px;flex-shrink:0}
.stat-icon.blue{background:rgba(79,142,247,.12);color:var(--accent)}
.stat-icon.green{background:rgba(16,216,118,.12);color:var(--green)}
.stat-icon.purple{background:rgba(139,92,246,.12);color:var(--accent2)}
.stat-icon.orange{background:rgba(249,115,22,.12);color:var(--orange)}
.stat-icon.cyan{background:rgba(6,182,212,.12);color:var(--cyan)}
.stat-icon.red{background:rgba(239,68,68,.12);color:var(--red)}
.stat-val{font-size:18px;font-weight:700;line-height:1.1}
.stat-lbl{font-size:11px;color:var(--text3);margin-top:2px}
.progress-bar{height:4px;background:var(--bg-primary);border-radius:2px;overflow:hidden;margin-top:6px}
.progress-fill{height:100%;border-radius:2px;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .6s}

/* ═══════════════════════════════════════
   DASHBOARD
═══════════════════════════════════════ */
.dash-scroll{flex:1;overflow-y:auto;padding:10px;-webkit-overflow-scrolling:touch}
.dash-section{margin-bottom:14px}
.dash-section-title{font-size:12px;font-weight:700;color:var(--text3);text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px;padding:0 4px}
.quick-actions{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:14px;padding:0 2px}
.quick-action{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);padding:14px 10px;text-align:center;cursor:pointer;transition:all .15s}
.quick-action:active{transform:scale(.96);border-color:var(--accent)}
.quick-action i{font-size:22px;margin-bottom:6px;display:block}
.quick-action span{font-size:12px;font-weight:600;color:var(--text2)}
.ports-list{max-height:200px;overflow-y:auto}
.port-item{display:flex;align-items:center;justify-content:space-between;padding:8px 10px;border-bottom:1px solid var(--border);font-size:12px}
.port-num{font-family:var(--mono);font-weight:700;color:var(--accent)}
.port-proc{color:var(--text3)}

/* ═══════════════════════════════════════
   TERMINAL
═══════════════════════════════════════ */
.term-wrap{flex:1;display:flex;flex-direction:column;overflow:hidden}
.term-tabs{display:flex;align-items:center;background:var(--bg-secondary);border-bottom:1px solid var(--border);overflow-x:auto;flex-shrink:0;scrollbar-width:none}
.term-tabs::-webkit-scrollbar{display:none}
.term-tab{display:flex;align-items:center;gap:6px;padding:10px 14px;font-size:12px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap;color:var(--text3);transition:all .15s;background:none;border-top:none;border-left:none;border-right:none;font-family:var(--font)}
.term-tab.active{color:var(--green);border-bottom-color:var(--green)}
.term-tab .tab-x{opacity:.4;font-size:12px;padding:2px;border-radius:3px}
.term-tab .tab-x:hover{opacity:1;background:var(--red);color:#fff}
.add-term{padding:10px 14px;background:none;border:none;color:var(--text3);cursor:pointer;font-size:16px}
.add-term:hover{color:var(--green)}
.term-toolbar{padding:6px 10px;background:var(--bg-secondary);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex-shrink:0}
.term-body{flex:1;display:flex;flex-direction:column;overflow:hidden;position:relative}
.term-pane{display:none;flex:1;flex-direction:column;overflow:hidden}
.term-pane.active{display:flex}
.term-output{flex:1;background:#060a12;padding:10px;overflow-y:auto;font-family:var(--mono);font-size:12.5px;line-height:1.7;-webkit-overflow-scrolling:touch}
.term-line{margin:1px 0;word-break:break-all}
.term-line.stdout{color:#e2e8f0}
.term-line.stderr{color:#f87171}
.term-line.info{color:#60a5fa}
.term-line.exit-0{color:#34d399;font-style:italic}
.term-line.exit-error{color:#f87171;font-style:italic}
.term-input-wrap{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#0c1018;border-top:1px solid var(--border);flex-shrink:0}
.term-prompt{color:var(--green);font-family:var(--mono);font-size:13px}
.term-input{flex:1;background:none;border:none;outline:none;color:var(--text);font-family:var(--mono);font-size:13px;caret-color:var(--green)}

/* ═══════════════════════════════════════
   FILE MANAGER
═══════════════════════════════════════ */
.fm{flex:1;display:flex;flex-direction:column;overflow:hidden}
.fm-toolbar{padding:8px 10px;background:var(--bg-secondary);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:6px;flex-wrap:wrap;flex-shrink:0}
.fm-breadcrumb{display:flex;align-items:center;gap:3px;font-size:12px;color:var(--text3);flex:1;min-width:0;overflow-x:auto;white-space:nowrap;scrollbar-width:none;flex-wrap:nowrap}
.fm-breadcrumb::-webkit-scrollbar{display:none}
.fm-crumb{cursor:pointer;padding:3px 6px;border-radius:5px;color:var(--accent);font-weight:500;transition:background .15s;flex-shrink:0}
.fm-crumb:hover{background:rgba(79,142,247,.1)}
.fm-sep{color:var(--text3);flex-shrink:0}
.fm-actions{display:flex;gap:4px;flex-shrink:0}
.fm-list{flex:1;overflow-y:auto;padding:8px;-webkit-overflow-scrolling:touch}
.fm-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(100px,1fr));gap:8px}
.fm-item{background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);padding:12px 8px;text-align:center;cursor:pointer;transition:all .15s;position:relative;-webkit-user-select:none;user-select:none}
.fm-item:active{transform:scale(.96);border-color:var(--accent)}
.fm-item.selected{border-color:var(--accent);background:rgba(79,142,247,.08)}
.fm-item-icon{font-size:28px;margin-bottom:6px;display:block}
.fm-item-icon.fa-folder{color:var(--orange)}
.fm-item-name{font-size:11px;word-break:break-all;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;line-height:1.3;color:var(--text2)}
.fm-item-size{font-size:10px;color:var(--text3);margin-top:3px}
/* Upload zone */
.fm-upload{border:2px dashed var(--border2);border-radius:12px;padding:24px 16px;text-align:center;cursor:pointer;transition:all .2s;background:var(--bg-card);margin:8px}
.fm-upload:active,.fm-upload.dragover{border-color:var(--accent);background:rgba(79,142,247,.05)}
.fm-upload i{font-size:28px;color:var(--text3);margin-bottom:8px;display:block}
.fm-upload p{font-size:13px;color:var(--text3)}
.upload-progress{padding:8px 12px;margin:4px 8px;background:var(--bg-card);border:1px solid var(--border);border-radius:8px;font-size:12px}
/* Context menu */
.ctx-menu{position:fixed;background:var(--bg-card);border:1px solid var(--border2);border-radius:10px;padding:6px;z-index:600;min-width:160px;box-shadow:0 8px 24px rgba(0,0,0,.5);display:none}
.ctx-menu.show{display:block}
.ctx-item{display:flex;align-items:center;gap:8px;padding:9px 12px;font-size:13px;cursor:pointer;border-radius:6px;color:var(--text2);transition:all .1s}
.ctx-item:hover{background:var(--bg-hover);color:var(--text)}
.ctx-item.danger{color:var(--red)}
.ctx-item.danger:hover{background:rgba(239,68,68,.1)}
.ctx-sep{height:1px;background:var(--border);margin:4px 8px}

/* ═══════════════════════════════════════
   EDITOR
═══════════════════════════════════════ */
.editor-wrap{flex:1;display:flex;flex-direction:column;overflow:hidden}
.editor-tabs{display:flex;align-items:center;background:var(--bg-secondary);border-bottom:1px solid var(--border);overflow-x:auto;flex-shrink:0;padding:0 6px;scrollbar-width:none}
.editor-tabs::-webkit-scrollbar{display:none}
.editor-tab{display:flex;align-items:center;gap:6px;padding:9px 14px;font-size:12px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap;color:var(--text3);transition:all .15s}
.editor-tab.active{color:var(--accent);border-bottom-color:var(--accent)}
.editor-tab .etab-x{opacity:.4;font-size:11px;padding:2px;border-radius:3px}
.editor-tab .etab-x:hover{opacity:1;background:var(--red);color:#fff}
.editor-toolbar{padding:6px 10px;background:var(--bg-secondary);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:6px;flex-shrink:0}
#monaco-editor{flex:1;min-height:0}
.editor-empty{flex:1;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:12px;color:var(--text3)}
.editor-empty i{font-size:40px;opacity:.3}
.editor-empty p{font-size:14px}

/* ═══════════════════════════════════════
   AI CHAT
═══════════════════════════════════════ */
.ai-wrap{flex:1;display:flex;flex-direction:column;overflow:hidden}
.ai-header{padding:10px 14px;background:var(--bg-secondary);border-bottom:1px solid var(--border);display:flex;align-items:center;gap:8px;flex-shrink:0}
.ai-model-sel{padding:6px 10px;background:var(--bg-card);border:1px solid var(--border);border-radius:8px;color:var(--text);font-size:12px;outline:none;font-family:var(--font);cursor:pointer;-webkit-appearance:none}
.ai-messages{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:12px;-webkit-overflow-scrolling:touch}
.ai-msg{display:flex;gap:8px;animation:fadeIn .3s}
.ai-msg.user{flex-direction:row-reverse}
.ai-avatar{width:30px;height:30px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;flex-shrink:0;font-weight:700}
.ai-avatar.u{background:var(--accent);color:#fff}
.ai-avatar.a{background:var(--accent2);color:#fff}
.ai-bubble{max-width:82%;padding:10px 14px;border-radius:12px;font-size:13px;line-height:1.7}
.ai-msg.user .ai-bubble{background:var(--accent);color:#fff;border-bottom-left-radius:4px}
.ai-msg.assistant .ai-bubble{background:var(--bg-card);border:1px solid var(--border);border-bottom-right-radius:4px}
.ai-bubble pre{background:var(--bg-primary);padding:8px;border-radius:6px;overflow-x:auto;font-size:12px;margin:6px 0;font-family:var(--mono)}
.ai-bubble code{font-family:var(--mono);font-size:12px;background:rgba(0,0,0,.3);padding:1px 4px;border-radius:3px}
.ai-input-area{padding:10px;border-top:1px solid var(--border);background:var(--bg-secondary);display:flex;gap:8px;align-items:flex-end;flex-shrink:0}
.ai-input{flex:1;background:var(--bg-card);border:1px solid var(--border);border-radius:12px;padding:10px 14px;color:var(--text);font-size:13px;resize:none;max-height:100px;outline:none;transition:border-color .2s;font-family:var(--font)}
.ai-input:focus{border-color:var(--accent)}
.ai-send{width:40px;height:40px;border:none;background:var(--accent);color:#fff;border-radius:50%;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:15px;transition:all .15s;flex-shrink:0}
.ai-send:active{transform:scale(.9)}
.ai-quick{display:flex;gap:6px;padding:8px 14px;overflow-x:auto;flex-shrink:0;scrollbar-width:none}
.ai-quick::-webkit-scrollbar{display:none}
.ai-quick-btn{padding:6px 12px;background:var(--bg-card);border:1px solid var(--border);border-radius:20px;font-size:11px;color:var(--text2);cursor:pointer;white-space:nowrap;transition:all .15s;font-family:var(--font)}
.ai-quick-btn:active{border-color:var(--accent);color:var(--accent)}
.ai-typing{display:flex;align-items:center;gap:6px;padding:8px 14px;font-size:12px;color:var(--text3)}
.typing-dots span{display:inline-block;width:6px;height:6px;background:var(--accent2);border-radius:50%;animation:blink 1.4s infinite both;margin:0 1px}
.typing-dots span:nth-child(2){animation-delay:.2s}
.typing-dots span:nth-child(3){animation-delay:.4s}
@keyframes blink{0%,80%,100%{opacity:.2;transform:scale(.8)}40%{opacity:1;transform:scale(1)}}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}

/* ═══════════════════════════════════════
   SETTINGS
═══════════════════════════════════════ */
.settings-scroll{flex:1;overflow-y:auto;padding:12px;-webkit-overflow-scrolling:touch}
.settings-section{margin-bottom:16px}
.settings-section-title{font-size:13px;font-weight:700;color:var(--text2);margin-bottom:10px;display:flex;align-items:center;gap:7px}
.setting-row{display:flex;align-items:center;justify-content:space-between;padding:12px;background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);margin-bottom:8px}
.setting-info{flex:1}
.setting-name{font-size:13px;font-weight:600}
.setting-desc{font-size:11px;color:var(--text3);margin-top:2px}
.toggle{width:44px;height:24px;background:var(--border2);border-radius:12px;cursor:pointer;position:relative;transition:background .2s;flex-shrink:0}
.toggle.on{background:var(--green)}
.toggle::after{content:'';position:absolute;width:20px;height:20px;background:#fff;border-radius:50%;top:2px;right:2px;transition:transform .2s}
.toggle.on::after{transform:translateX(-20px)}

/* Bot section */
.bot-status{display:flex;align-items:center;gap:8px;padding:12px;background:var(--bg-card);border:1px solid var(--border);border-radius:var(--radius);margin-bottom:10px}
.bot-dot{width:10px;height:10px;border-radius:50%}
.bot-dot.running{background:var(--green);box-shadow:0 0 8px var(--green)}
.bot-dot.stopped{background:var(--red)}

/* Backup list */
.backup-item{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;background:var(--bg-card);border:1px solid var(--border);border-radius:8px;margin-bottom:6px;font-size:12px}

/* ═══════════════════════════════════════
   DESKTOP OVERRIDES (>768px)
═══════════════════════════════════════ */
@media(min-width:769px){
  .bottomnav{display:none}
  .topbar{height:54px;padding:0 18px}
  .topbar::after{content:'';display:flex;align-items:stretch}
  .desktop-tabs{display:flex;align-items:stretch;margin-right:20px;gap:0;height:100%}
  .dtab{display:flex;align-items:center;gap:7px;padding:0 16px;cursor:pointer;color:var(--text3);font-size:13px;font-weight:500;border-bottom:2px solid transparent;transition:all .15s;white-space:nowrap}
  .dtab:hover{color:var(--text);background:rgba(255,255,255,.02)}
  .dtab.active{color:var(--accent);border-bottom-color:var(--accent)}
  .stats-grid{grid-template-columns:repeat(3,1fr)}
  .fm-grid{grid-template-columns:repeat(auto-fill,minmax(120px,1fr))}
  .ai-wrap{flex-direction:row}
  .ai-sidebar{width:220px;border-left:1px solid var(--border);display:flex;flex-direction:column;padding:10px;gap:8px;overflow-y:auto}
  .ai-main{flex:1;display:flex;flex-direction:column}
  .quick-actions{grid-template-columns:repeat(4,1fr)}
}
@media(max-width:768px){
  .desktop-tabs{display:none !important}
  .ai-sidebar{display:none !important}
  .topbar-clock{display:none}
}
</style>
</head>
<body>
<div class="app" id="app">
  <!-- TOAST -->
  <div class="toast-container" id="toasts"></div>

  <!-- TOP BAR -->
  <div class="topbar">
    <div class="topbar-logo"><img src="{{ logo_url }}" alt="E" onerror="this.outerHTML='<span style=\\'color:#fff;font-weight:800;font-size:14px\\'>E</span>'"></div>
    <span class="topbar-title">ELMODMEN VPS</span>
    <div class="desktop-tabs" id="desktopTabs">
      <button class="dtab active" data-tab="dashboard" onclick="switchTab('dashboard')"><i class="fas fa-chart-pie"></i> <span>لوحة التحكم</span></button>
      <button class="dtab" data-tab="terminal" onclick="switchTab('terminal')"><i class="fas fa-terminal"></i> <span>الطرفية</span></button>
      <button class="dtab" data-tab="files" onclick="switchTab('files')"><i class="fas fa-folder-open"></i> <span>الملفات</span></button>
      <button class="dtab" data-tab="editor" onclick="switchTab('editor')"><i class="fas fa-code"></i> <span>المحرر</span></button>
      <button class="dtab" data-tab="ai" onclick="switchTab('ai')"><i class="fas fa-robot"></i> <span>الذكاء</span></button>
      <button class="dtab" data-tab="settings" onclick="switchTab('settings')"><i class="fas fa-cog"></i> <span>الإعدادات</span></button>
    </div>
    <div class="topbar-spacer"></div>
    <span class="topbar-clock" id="clock"></span>
    <div class="topbar-status"></div>
    <div class="topbar-user" id="userChip">
      <div class="topbar-avatar">{{ session.username[0]|upper }}</div>
      <span>{{ session.username }}</span>
    </div>
    <button class="topbar-logout" onclick="location.href='/logout'" title="تسجيل الخروج"><i class="fas fa-sign-out-alt"></i></button>
  </div>

  <!-- ═══ PANELS ═══ -->
  <div class="main">
    <!-- DASHBOARD -->
    <div class="panel active" id="panel-dashboard">
      <div class="dash-scroll">
        <div class="stats-grid" id="statsGrid">
          <div class="stat"><div class="stat-icon blue"><i class="fas fa-microchip"></i></div><div><div class="stat-val" id="cpuVal">0%</div><div class="stat-lbl">المعالج</div><div class="progress-bar"><div class="progress-fill" id="cpuBar" style="width:0%"></div></div></div></div>
          <div class="stat"><div class="stat-icon green"><i class="fas fa-memory"></i></div><div><div class="stat-val" id="ramVal">0%</div><div class="stat-lbl">الذاكرة</div><div class="progress-bar"><div class="progress-fill" id="ramBar" style="width:0%"></div></div></div></div>
          <div class="stat"><div class="stat-icon purple"><i class="fas fa-hard-drive"></i></div><div><div class="stat-val" id="diskVal">0%</div><div class="stat-lbl">القرص</div><div class="progress-bar"><div class="progress-fill" id="diskBar" style="width:0%"></div></div></div></div>
          <div class="stat"><div class="stat-icon orange"><i class="fas fa-clock"></i></div><div><div class="stat-val" id="uptimeVal">-</div><div class="stat-lbl">وقت التشغيل</div></div></div>
          <div class="stat"><div class="stat-icon cyan"><i class="fas fa-network-wired"></i></div><div><div class="stat-val" id="netVal">-</div><div class="stat-lbl">الشبكة ↑↓</div></div></div>
          <div class="stat"><div class="stat-icon red"><i class="fas fa-list-check"></i></div><div><div class="stat-val" id="procVal">0</div><div class="stat-lbl">العمليات</div></div></div>
        </div>
        <div class="dash-section" style="padding:0 12px">
          <div class="dash-section-title">إجراءات سريعة</div>
          <div class="quick-actions">
            <div class="quick-action" onclick="switchTab('terminal')"><i class="fas fa-terminal" style="color:var(--green)"></i><span>طرفية جديدة</span></div>
            <div class="quick-action" onclick="switchTab('files')"><i class="fas fa-upload" style="color:var(--accent)"></i><span>رفع ملفات</span></div>
            <div class="quick-action" onclick="switchTab('ai')"><i class="fas fa-robot" style="color:var(--accent2)"></i><span>مساعد AI</span></div>
            <div class="quick-action" onclick="createBackup()"><i class="fas fa-shield" style="color:var(--cyan)"></i><span>نسخة احتياطية</span></div>
          </div>
        </div>
        <div class="dash-section" style="padding:0 12px">
          <div class="card">
            <div class="card-head"><span class="card-title"><i class="fas fa-plug"></i> المنافذ المفتوحة</span><button class="btn btn-s btn-sm" onclick="refreshPorts()"><i class="fas fa-refresh"></i></button></div>
            <div class="ports-list" id="portsList"><div style="padding:12px;text-align:center;color:var(--text3)">جارٍ التحميل...</div></div>
          </div>
        </div>
        <div class="dash-section" style="padding:0 12px">
          <div class="card">
            <div class="card-head"><span class="card-title"><i class="fas fa-cogs"></i> العمليات الجارية</span><span class="btn btn-s btn-sm" id="procCount">0</span></div>
            <div id="runningList"><div style="padding:12px;text-align:center;color:var(--text3)">لا توجد عمليات</div></div>
          </div>
        </div>
      </div>
    </div>

    <!-- TERMINAL -->
    <div class="panel" id="panel-terminal">
      <div class="term-wrap">
        <div class="term-tabs" id="termTabs">
          <button class="term-tab active" data-tid="main"><i class="fas fa-terminal"></i> <span>الرئيسية</span></button>
          <button class="add-term" onclick="addTerminal()" title="طرفية جديدة">+</button>
        </div>
        <div class="term-toolbar">
          <button class="btn btn-s btn-sm" onclick="clearTerminal()"><i class="fas fa-eraser"></i> مسح</button>
          <button class="btn btn-s btn-sm" onclick="stopProcess()"><i class="fas fa-stop"></i> إيقاف</button>
          <button class="btn btn-s btn-sm" onclick="analyzeConsole()"><i class="fas fa-wand-magic-sparkles"></i> تحليل AI</button>
          <div style="flex:1"></div>
          <button class="btn btn-g btn-sm" onclick="showInstallDeps()"><i class="fas fa-download"></i> تثبيت المكتبات</button>
          <button class="btn btn-p btn-sm" onclick="showRunProject()"><i class="fas fa-play"></i> تشغيل</button>
        </div>
        <div class="term-body" id="termBody">
          <div class="term-pane active" data-tid="main">
            <div class="term-output" id="termOut-main"></div>
            <div class="term-input-wrap">
              <span class="term-prompt">$</span>
              <input class="term-input" id="termIn-main" placeholder="اكتب أمر..." data-tid="main">
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- FILES -->
    <div class="panel" id="panel-files">
      <div class="fm">
        <div class="fm-toolbar">
          <div class="fm-breadcrumb" id="fmBreadcrumb"></div>
          <div class="fm-actions">
            <button class="btn btn-s btn-sm" onclick="fmRefresh()"><i class="fas fa-refresh"></i></button>
            <button class="btn btn-s btn-sm" onclick="showNewFolder()"><i class="fas fa-folder-plus"></i></button>
            <button class="btn btn-s btn-sm" onclick="showNewFile()"><i class="fas fa-file-plus"></i></button>
            <button class="btn btn-p btn-sm" onclick="document.getElementById('fileInput').click()"><i class="fas fa-upload"></i> رفع</button>
            <input type="file" id="fileInput" multiple hidden onchange="uploadFiles(this.files)">
          </div>
        </div>
        <div class="fm-list" id="fmList"></div>
        <div class="fm-upload" id="fmUploadZone" onclick="document.getElementById('fileInput').click()">
          <i class="fas fa-cloud-arrow-up"></i>
          <p>اسحب الملفات هنا أو انقر للرفع</p>
        </div>
        <div id="uploadProgress" style="display:none"></div>
      </div>
    </div>

    <!-- EDITOR -->
    <div class="panel" id="panel-editor">
      <div class="editor-wrap">
        <div class="editor-tabs" id="editorTabs"></div>
        <div class="editor-toolbar" id="editorToolbar" style="display:none">
          <button class="btn btn-g btn-sm" onclick="saveFile()"><i class="fas fa-save"></i> حفظ</button>
          <button class="btn btn-s btn-sm" onclick="analyzeCurrentFile()"><i class="fas fa-wand-magic-sparkles"></i> تحليل AI</button>
          <button class="btn btn-s btn-sm" onclick="runCurrentFile()"><i class="fas fa-play"></i> تشغيل</button>
          <div style="flex:1"></div>
          <span id="editorLang" style="font-size:11px;color:var(--text3)"></span>
        </div>
        <div id="monaco-editor"></div>
        <div class="editor-empty" id="editorEmpty">
          <i class="fas fa-code"></i>
          <p>افتح ملفاً من مدير الملفات</p>
        </div>
      </div>
    </div>

    <!-- AI CHAT -->
    <div class="panel" id="panel-ai">
      <div class="ai-wrap">
        <div class="ai-sidebar">
          <div style="font-size:13px;font-weight:700;margin-bottom:8px"><i class="fas fa-robot"></i> المساعد الذكي</div>
          <select class="ai-model-sel" id="aiModelSel" style="width:100%">
            <option value="chat">💬 GPT-OSS 20B</option>
            <option value="console">🔧 Qwen 3.5 397B</option>
            <option value="analyze">📊 MiniMax M2.7</option>
            <option value="file">📄 Gemma 4 31B</option>
          </select>
          <button class="btn btn-s btn-sm" onclick="clearChat()" style="width:100%;justify-content:center"><i class="fas fa-trash"></i> محادثة جديدة</button>
          <div style="flex:1"></div>
          <div style="font-size:10px;color:var(--text3);text-align:center">NVIDIA AI API</div>
        </div>
        <div class="ai-main">
          <div class="ai-header">
            <i class="fas fa-robot" style="color:var(--accent2)"></i>
            <span style="font-weight:700;font-size:14px">المساعد الذكي</span>
            <div style="flex:1"></div>
            <select class="ai-model-sel" id="aiModelSelMobile">
              <option value="chat">GPT-OSS 20B</option>
              <option value="console">Qwen 3.5</option>
              <option value="analyze">MiniMax</option>
              <option value="file">Gemma 4</option>
            </select>
            <button class="btn btn-s btn-sm" onclick="clearChat()"><i class="fas fa-trash"></i></button>
          </div>
          <div class="ai-quick">
            <button class="ai-quick-btn" onclick="quickAI('حلل آخر خطأ في الكونسول')">🔧 حل خطأ</button>
            <button class="ai-quick-btn" onclick="quickAI('ما هي المكتبات المطلوبة للمشروع الحالي؟')">📦 اكتشاف مكتبات</button>
            <button class="ai-quick-btn" onclick="quickAI('اشرح لي كيف أشغل مشروع Python')">🚀 تشغيل مشروع</button>
            <button class="ai-quick-btn" onclick="quickAI('ما هي أفضل الممارسات لتأمين السيرفر؟')">🔒 تأمين السيرفر</button>
          </div>
          <div class="ai-messages" id="aiMessages">
            <div class="ai-msg assistant">
              <div class="ai-avatar a"><i class="fas fa-robot"></i></div>
              <div class="ai-bubble">مرحباً! أنا المساعد الذكي. كيف يمكنني مساعدتك؟</div>
            </div>
          </div>
          <div class="ai-typing" id="aiTyping" style="display:none">
            <div class="typing-dots"><span></span><span></span><span></span></div>
            <span>يكتب...</span>
          </div>
          <div class="ai-input-area">
            <textarea class="ai-input" id="aiInput" rows="1" placeholder="اكتب رسالتك..."></textarea>
            <button class="ai-send" onclick="sendAI()"><i class="fas fa-paper-plane"></i></button>
          </div>
        </div>
      </div>
    </div>

    <!-- SETTINGS -->
    <div class="panel" id="panel-settings">
      <div class="settings-scroll">
        <!-- Bot -->
        <div class="settings-section">
          <div class="settings-section-title"><i class="fas fa-robot"></i> إدارة البوت</div>
          <div class="bot-status" id="botStatus">
            <div class="bot-dot stopped" id="botDot"></div>
            <div style="flex:1"><div style="font-size:13px;font-weight:600" id="botStatusText">متوقف</div><div style="font-size:11px;color:var(--text3)" id="botPidText"></div></div>
            <button class="btn btn-g btn-sm" id="botStartBtn" onclick="toggleBot()"><i class="fas fa-play"></i> تشغيل</button>
          </div>
          <div class="form-group">
            <label class="form-label">توكن البوت</label>
            <input class="form-input" id="botToken" type="password" placeholder="Bot Token">
          </div>
          <button class="btn btn-p btn-sm" onclick="saveBotConfig()"><i class="fas fa-save"></i> حفظ التوكن</button>
        </div>

        <!-- Users -->
        <div class="settings-section">
          <div class="settings-section-title"><i class="fas fa-users"></i> المستخدمون</div>
          <div id="usersList"></div>
          <button class="btn btn-p btn-sm" onclick="showAddUser()" style="margin-top:8px"><i class="fas fa-user-plus"></i> إضافة مستخدم</button>
        </div>

        <!-- Backups -->
        <div class="settings-section">
          <div class="settings-section-title"><i class="fas fa-shield"></i> النسخ الاحتياطية</div>
          <button class="btn btn-g btn-sm" onclick="createBackup()" style="margin-bottom:10px"><i class="fas fa-plus"></i> إنشاء نسخة</button>
          <div id="backupsList"></div>
        </div>

        <!-- Scheduler -->
        <div class="settings-section">
          <div class="settings-section-title"><i class="fas fa-clock"></i> المهام المجدولة</div>
          <div id="schedulerList"></div>
          <button class="btn btn-p btn-sm" onclick="showAddJob()" style="margin-top:8px"><i class="fas fa-plus"></i> إضافة مهمة</button>
        </div>

        <!-- Owner Settings -->
        <div class="settings-section">
          <div class="settings-section-title"><i class="fas fa-gear"></i> إعدادات عامة</div>
          <div class="setting-row">
            <div class="setting-info"><div class="setting-name">تغيير كلمة المرور</div><div class="setting-desc">تحديث كلمة مرور الحساب</div></div>
            <button class="btn btn-s btn-sm" onclick="showChangePassword()"><i class="fas fa-key"></i></button>
          </div>
          <div class="setting-row">
            <div class="setting-info"><div class="setting-name">نفق Cloudflare</div><div class="setting-desc">إنشاء رابط عام للوحة</div></div>
            <button class="btn btn-s btn-sm" onclick="showCloudflare()"><i class="fas fa-cloud"></i></button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- BOTTOM NAV (Mobile) -->
  <div class="bottomnav" id="bottomNav">
    <button class="bnav-item active" data-tab="dashboard" onclick="switchTab('dashboard')"><i class="fas fa-chart-pie"></i><span>الرئيسية</span></button>
    <button class="bnav-item" data-tab="terminal" onclick="switchTab('terminal')"><i class="fas fa-terminal"></i><span>الطرفية</span></button>
    <button class="bnav-item" data-tab="files" onclick="switchTab('files')"><i class="fas fa-folder"></i><span>الملفات</span></button>
    <button class="bnav-item" data-tab="editor" onclick="switchTab('editor')"><i class="fas fa-code"></i><span>المحرر</span></button>
    <button class="bnav-item" data-tab="ai" onclick="switchTab('ai')"><i class="fas fa-robot"></i><span>الذكاء</span></button>
    <button class="bnav-item" data-tab="settings" onclick="switchTab('settings')"><i class="fas fa-cog"></i><span>الإعدادات</span></button>
  </div>

  <!-- CONTEXT MENU -->
  <div class="ctx-menu" id="ctxMenu">
    <div class="ctx-item" onclick="ctxAction('open')"><i class="fas fa-folder-open"></i> فتح</div>
    <div class="ctx-item" onclick="ctxAction('edit')"><i class="fas fa-edit"></i> تعديل</div>
    <div class="ctx-item" onclick="ctxAction('rename')"><i class="fas fa-pen"></i> إعادة تسمية</div>
    <div class="ctx-item" onclick="ctxAction('download')"><i class="fas fa-download"></i> تحميل</div>
    <div class="ctx-item" onclick="ctxAction('run')"><i class="fas fa-play"></i> تشغيل</div>
    <div class="ctx-sep"></div>
    <div class="ctx-item danger" onclick="ctxAction('delete')"><i class="fas fa-trash"></i> حذف</div>
  </div>

  <!-- MODALS -->
  <div class="modal-bg" id="modalBg" onclick="if(event.target===this)closeModal()">
    <div class="modal" id="modalContent"></div>
  </div>
</div>

<script>
// ═══════════════════════════════════════
//  APP STATE
// ═══════════════════════════════════════
const S = {
  tab: 'dashboard',
  fm: { path: '/', items: [] },
  terms: { main: { pid: null, procId: null } },
  activeTerm: 'main',
  termCounter: 1,
  editor: { tabs: [], active: null, instance: null, models: {} },
  ai: { history: [], typing: false },
  ctxTarget: null
};
const socket = io();

// ═══════════════════════════════════════
//  TAB SWITCHING
// ═══════════════════════════════════════
function switchTab(tab) {
  S.tab = tab;
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.getElementById('panel-' + tab)?.classList.add('active');
  document.querySelectorAll('.bnav-item,.dtab').forEach(b => {
    b.classList.toggle('active', b.dataset.tab === tab);
  });
  if (tab === 'dashboard') refreshStats();
  if (tab === 'files') fmRefresh();
  if (tab === 'editor' && S.editor.instance) S.editor.instance.layout();
}
// Register nav buttons safely after DOM ready
function initNavButtons() {
  document.querySelectorAll('.bnav-item,.dtab').forEach(b => {
    const tab = b.dataset.tab;
    if (tab) b.onclick = function(e) { e.preventDefault(); switchTab(tab); };
  });
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initNavButtons);
} else {
  initNavButtons();
}
setTimeout(initNavButtons, 500);

// ═══════════════════════════════════════
//  TOAST NOTIFICATIONS
// ═══════════════════════════════════════
function toast(msg, type = 'info') {
  const c = document.getElementById('toasts');
  const t = document.createElement('div');
  t.className = 'toast ' + type;
  const icons = { success: 'fa-check-circle', error: 'fa-exclamation-circle', info: 'fa-info-circle' };
  t.innerHTML = '<i class="fas ' + (icons[type] || icons.info) + '"></i> ' + msg;
  c.appendChild(t);
  setTimeout(() => { t.style.animation = 'toastOut .3s forwards'; setTimeout(() => t.remove(), 300); }, 3500);
}

// ═══════════════════════════════════════
//  CLOCK
// ═══════════════════════════════════════
function updateClock() {
  const d = new Date();
  const el = document.getElementById('clock');
  if (el) el.textContent = d.toLocaleTimeString('en-US', { hour12: false });
}
setInterval(updateClock, 1000);
updateClock();

// ═══════════════════════════════════════
//  MODAL
// ═══════════════════════════════════════
function showModal(title, content) {
  document.getElementById('modalContent').innerHTML =
    '<div class="modal-head"><span class="modal-title">' + title + '</span><button class="modal-x" onclick="closeModal()"><i class="fas fa-times"></i></button></div>' + content;
  document.getElementById('modalBg').classList.add('show');
}
function closeModal() { document.getElementById('modalBg').classList.remove('show'); }

// ═══════════════════════════════════════
//  DASHBOARD
// ═══════════════════════════════════════
async function refreshStats() {
  try {
    const r = await fetch('/api/stats');
    const d = await r.json();
    document.getElementById('cpuVal').textContent = d.cpu_percent + '%';
    document.getElementById('cpuBar').style.width = d.cpu_percent + '%';
    document.getElementById('ramVal').textContent = d.mem_percent + '%';
    document.getElementById('ramBar').style.width = d.mem_percent + '%';
    document.getElementById('diskVal').textContent = d.disk_percent + '%';
    document.getElementById('diskBar').style.width = d.disk_percent + '%';
    document.getElementById('uptimeVal').textContent = d.uptime;
    document.getElementById('netVal').textContent = '↑' + d.net_sent + ' ↓' + d.net_recv;
    document.getElementById('procVal').textContent = d.processes;
  } catch(e) {}
}
async function refreshPorts() {
  try {
    const r = await fetch('/api/ports');
    const d = await r.json();
    const el = document.getElementById('portsList');
    if (!d.length) { el.innerHTML = '<div style="padding:12px;text-align:center;color:var(--text3)">لا توجد منافذ</div>'; return; }
    el.innerHTML = d.map(p => '<div class="port-item"><span class="port-num">:' + p.port + '</span><span class="port-proc">' + p.process + '</span><span style="font-size:11px;color:var(--text3)">PID ' + (p.pid||'-') + '</span></div>').join('');
  } catch(e) {}
}
async function refreshRunning() {
  try {
    const r = await fetch('/api/processes');
    const d = await r.json();
    const el = document.getElementById('runningList');
    const cnt = document.getElementById('procCount');
    cnt.textContent = Object.keys(d).length;
    if (!Object.keys(d).length) { el.innerHTML = '<div style="padding:12px;text-align:center;color:var(--text3)">لا توجد عمليات</div>'; return; }
    el.innerHTML = Object.entries(d).map(([id, p]) =>
      '<div class="port-item"><span style="font-weight:600;font-size:12px">' + p.name + '</span><span style="font-size:11px;color:var(--text3)">PID ' + p.pid + '</span><button class="btn btn-r btn-sm" onclick="killProcess(\'' + id + '\')"><i class="fas fa-stop"></i></button></div>'
    ).join('');
  } catch(e) {}
}
setInterval(() => { if (S.tab === 'dashboard') { refreshStats(); refreshRunning(); } }, 5000);
refreshStats(); refreshPorts(); refreshRunning();

// ═══════════════════════════════════════
//  TERMINAL
// ═══════════════════════════════════════
let termHistory = {};
let histIdx = {};
function addTerminal() {
  S.termCounter++;
  const tid = 'term_' + S.termCounter;
  S.terms[tid] = { pid: null, procId: null };
  const tabBar = document.getElementById('termTabs');
  const btn = document.createElement('button');
  btn.className = 'term-tab';
  btn.dataset.tid = tid;
  btn.innerHTML = '<i class="fas fa-terminal"></i> <span>طرفية ' + S.termCounter + '</span> <span class="tab-x" onclick="event.stopPropagation();closeTerminal(\'' + tid + '\')">×</span>';
  btn.addEventListener('click', () => activateTerminal(tid));
  tabBar.insertBefore(btn, tabBar.querySelector('.add-term'));
  const body = document.getElementById('termBody');
  const pane = document.createElement('div');
  pane.className = 'term-pane';
  pane.dataset.tid = tid;
  pane.innerHTML = '<div class="term-output" id="termOut-' + tid + '"></div><div class="term-input-wrap"><span class="term-prompt">$</span><input class="term-input" id="termIn-' + tid + '" placeholder="اكتب أمر..." data-tid="' + tid + '"></div>';
  body.appendChild(pane);
  setupTermInput(tid);
  activateTerminal(tid);
}
function activateTerminal(tid) {
  S.activeTerm = tid;
  document.querySelectorAll('.term-tab').forEach(t => t.classList.toggle('active', t.dataset.tid === tid));
  document.querySelectorAll('.term-pane').forEach(p => p.classList.toggle('active', p.dataset.tid === tid));
  document.getElementById('termIn-' + tid)?.focus();
}
function closeTerminal(tid) {
  if (tid === 'main') return;
  if (S.terms[tid]?.procId) killProcess(S.terms[tid].procId);
  delete S.terms[tid];
  document.querySelector('.term-tab[data-tid="' + tid + '"]')?.remove();
  document.querySelector('.term-pane[data-tid="' + tid + '"]')?.remove();
  activateTerminal('main');
}
function clearTerminal() {
  const out = document.getElementById('termOut-' + S.activeTerm);
  if (out) out.innerHTML = '';
}
function setupTermInput(tid) {
  const inp = document.getElementById('termIn-' + tid);
  if (!inp) return;
  termHistory[tid] = termHistory[tid] || [];
  histIdx[tid] = -1;
  inp.addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const cmd = inp.value.trim();
      if (!cmd) return;
      termHistory[tid].unshift(cmd);
      histIdx[tid] = -1;
      inp.value = '';
      appendTerm(tid, '$ ' + cmd, 'info');
      // Always run as a new command — terminal behaves like a shell
      try {
        const r = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd, term_id:tid}) });
        const d = await r.json();
        if (d.process_id) {
          S.terms[tid].procId = d.process_id;
          S.terms[tid].pid = d.pid;
        } else if (d.error) {
          appendTerm(tid, '❌ ' + d.error, 'stderr');
        }
      } catch(e) { appendTerm(tid, '❌ خطأ في الاتصال', 'stderr'); }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (termHistory[tid].length && histIdx[tid] < termHistory[tid].length - 1) {
        histIdx[tid]++;
        inp.value = termHistory[tid][histIdx[tid]];
      }
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (histIdx[tid] > 0) { histIdx[tid]--; inp.value = termHistory[tid][histIdx[tid]]; }
      else { histIdx[tid] = -1; inp.value = ''; }
    }
  });
}
setupTermInput('main');

function appendTerm(tid, text, type) {
  const out = document.getElementById('termOut-' + tid);
  if (!out) return;
  const line = document.createElement('div');
  line.className = 'term-line ' + (type || 'stdout');
  line.textContent = text;
  out.appendChild(line);
  out.scrollTop = out.scrollHeight;
}
socket.on('console_output', (d) => {
  const tid = d.term_id || 'main';
  let type = d.type || 'stdout';
  if (d.type === 'exit') {
    type = d.exit_code === 0 ? 'exit-0' : 'exit-error';
    // Reset process state on exit
    if (S.terms[tid]) { S.terms[tid].procId = null; S.terms[tid].pid = null; }
  }
  appendTerm(tid, d.line, type);
});
socket.on('process_ended', (d) => {
  const tid = d.term_id || 'main';
  if (S.terms[tid]) { S.terms[tid].procId = null; S.terms[tid].pid = null; }
});

async function stopProcess() {
  const t = S.terms[S.activeTerm];
  if (t?.procId) {
    try {
      await fetch('/api/process/stop', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({process_id:t.procId}) });
      t.procId = null; t.pid = null;
      toast('تم إيقاف العملية', 'success');
    } catch(e) { toast('خطأ في الإيقاف', 'error'); }
  } else {
    toast('لا توجد عملية جارية', 'info');
  }
}
async function killProcess(pid) {
  await fetch('/api/process/stop', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({process_id:pid}) });
  refreshRunning();
  toast('تم إيقاف العملية', 'success');
}
async function analyzeConsole() {
  const out = document.getElementById('termOut-' + S.activeTerm);
  if (!out || !out.textContent.trim()) { toast('الكونسول فارغ', 'error'); return; }
  toast('جارٍ التحليل...', 'info');
  try {
    const r = await fetch('/api/ai/analyze-console', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({output:out.textContent.slice(-2000)}) });
    const d = await r.json();
    showModal('🔍 تحليل AI', '<div style="font-size:13px;line-height:1.8;white-space:pre-wrap;max-height:60vh;overflow-y:auto;padding:8px">' + (d.analysis || d.error || 'لا يوجد تحليل') + '</div>');
  } catch(e) { toast('فشل التحليل', 'error'); }
}

// ═══════════════════════════════════════
//  INSTALL & RUN
// ═══════════════════════════════════════
async function showInstallDeps() {
  showModal('📦 تثبيت المكتبات', '<div class="form-group"><label class="form-label">المجلد</label><input class="form-input" id="depsDir" value="' + (S.fm.path || '/') + '"></div><div class="form-group"><label class="form-label">أو أمر مباشر</label><input class="form-input" id="depsCmd" placeholder="pip install -r requirements.txt"></div><div style="display:flex;gap:8px;margin-top:12px"><button class="btn btn-g" onclick="runInstallDeps()"><i class="fas fa-download"></i> تثبيت</button><button class="btn btn-v" onclick="discoverDeps()"><i class="fas fa-wand-magic-sparkles"></i> اكتشاف AI</button></div>');
}
async function runInstallDeps() {
  const dir = document.getElementById('depsDir')?.value;
  const cmd = document.getElementById('depsCmd')?.value;
  closeModal();
  switchTab('terminal');
  if (cmd) {
    const r = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd, cwd:dir, term_id:S.activeTerm}) });
    const d = await r.json();
    if (d.process_id) { S.terms[S.activeTerm].procId = d.process_id; S.terms[S.activeTerm].pid = d.pid; }
  } else {
    try {
      const r = await fetch('/api/deps/check', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({directory:dir}) });
      const d = await r.json();
      if (d.deps && d.deps.length) {
        for (const dep of d.deps) {
          appendTerm(S.activeTerm, '📦 تثبيت: ' + dep.cmd, 'info');
          const r2 = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:dep.cmd, cwd:dir, term_id:S.activeTerm}) });
          const d2 = await r2.json();
          if (d2.process_id) { S.terms[S.activeTerm].procId = d2.process_id; S.terms[S.activeTerm].pid = d2.pid; }
        }
      } else { toast('لم يتم العثور على ملفات مكتبات', 'info'); }
    } catch(e) { toast('خطأ', 'error'); }
  }
}
async function discoverDeps() {
  const dir = document.getElementById('depsDir')?.value;
  closeModal();
  toast('جارٍ اكتشاف المكتبات بالذكاء الاصطناعي...', 'info');
  try {
    const r = await fetch('/api/ai/discover-deps', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({directory:dir}) });
    const d = await r.json();
    showModal('🔍 المكتبات المكتشفة', '<div style="font-size:13px;line-height:1.8;white-space:pre-wrap;max-height:60vh;overflow-y:auto">' + (d.result || 'لا توجد نتائج') + '</div>');
  } catch(e) { toast('فشل الاكتشاف', 'error'); }
}
function showRunProject() {
  showModal('▶️ تشغيل المشروع', '<div class="form-group"><label class="form-label">الأمر</label><input class="form-input" id="runCmd" placeholder="python main.py"></div><div class="form-group"><label class="form-label">المجلد</label><input class="form-input" id="runDir" value="' + (S.fm.path || '/') + '"></div><button class="btn btn-g" onclick="runProject()" style="margin-top:8px"><i class="fas fa-play"></i> تشغيل</button>');
}
async function runProject() {
  const cmd = document.getElementById('runCmd')?.value;
  const dir = document.getElementById('runDir')?.value;
  if (!cmd) { toast('أدخل أمر التشغيل', 'error'); return; }
  closeModal();
  switchTab('terminal');
  const r = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd, cwd:dir, term_id:S.activeTerm}) });
  const d = await r.json();
  if (d.process_id) { S.terms[S.activeTerm].procId = d.process_id; S.terms[S.activeTerm].pid = d.pid; }
  toast('تم بدء التشغيل', 'success');
}

// ═══════════════════════════════════════
//  FILE MANAGER
// ═══════════════════════════════════════
async function fmNavigate(path) {
  try {
    const r = await fetch('/api/files?path=' + encodeURIComponent(path));
    const d = await r.json();
    if (d.error) { toast(d.error, 'error'); return; }
    S.fm.path = d.path;
    S.fm.items = d.items || [];
    renderFiles();
  } catch(e) { toast('خطأ في تحميل الملفات', 'error'); }
}
function fmRefresh() { fmNavigate(S.fm.path || '/'); }

function renderFiles() {
  // Breadcrumb
  const bc = document.getElementById('fmBreadcrumb');
  const parts = S.fm.path.split('/').filter(Boolean);
  let html = '<span class="fm-crumb" onclick="fmNavigate(\'/\')"><i class="fas fa-home"></i></span>';
  let buildPath = '';
  parts.forEach((p, i) => {
    buildPath += '/' + p;
    const bp = buildPath;
    html += '<span class="fm-sep">/</span><span class="fm-crumb" onclick="fmNavigate(\'' + bp + '\')">' + p + '</span>';
  });
  bc.innerHTML = html;
  // Grid
  const list = document.getElementById('fmList');
  if (!S.fm.items.length) {
    list.innerHTML = '<div style="padding:40px;text-align:center;color:var(--text3)"><i class="fas fa-folder-open" style="font-size:32px;opacity:.3;display:block;margin-bottom:10px"></i>المجلد فارغ</div>';
    return;
  }
  const dirs = S.fm.items.filter(f => f.is_dir).sort((a,b) => a.name.localeCompare(b.name));
  const files = S.fm.items.filter(f => !f.is_dir).sort((a,b) => a.name.localeCompare(b.name));
  const sorted = [...dirs, ...files];
  list.innerHTML = '<div class="fm-grid">' + sorted.map(f => {
    const icon = f.is_dir ? 'fa-folder' : f.icon.replace('fa-','').length ? f.icon : 'fa-file';
    const iconClass = f.is_dir ? 'fm-item-icon fa-solid ' + icon : 'fm-item-icon fa-solid fa-file';
    const brandIcons = ['fa-python','fa-js','fa-html5','fa-css3-alt','fa-php'];
    const isBrand = brandIcons.includes(icon);
    const iconHtml = isBrand ? '<i class="fm-item-icon fa-brands ' + icon + '"></i>' : '<i class="fm-item-icon fa-solid ' + icon + '"></i>';
    return '<div class="fm-item" data-path="' + f.path.replace(/\\/g,'/').replace(/'/g,"\\'") + '" data-name="' + f.name + '" data-dir="' + f.is_dir + '" onclick="fmClick(this,event)" oncontextmenu="fmContext(this,event)" ontouchstart="fmTouchStart(this,event)" ontouchend="fmTouchEnd(this,event)">' + iconHtml + '<div class="fm-item-name">' + f.name + '</div>' + (f.is_dir ? '' : '<div class="fm-item-size">' + f.size + '</div>') + '</div>';
  }).join('') + '</div>';
}

function fmClick(el, e) {
  if (el.dataset.dir === 'true') {
    fmNavigate(el.dataset.path);
  } else {
    openFileInEditor(el.dataset.path, el.dataset.name);
  }
}
let touchTimer;
function fmTouchStart(el, e) { touchTimer = setTimeout(() => fmContext(el, e), 500); }
function fmTouchEnd(el, e) { clearTimeout(touchTimer); }

function fmContext(el, e) {
  e.preventDefault();
  S.ctxTarget = { path: el.dataset.path, name: el.dataset.name, isDir: el.dataset.dir === 'true' };
  const menu = document.getElementById('ctxMenu');
  const x = Math.min(e.clientX || e.touches?.[0]?.clientX || 100, window.innerWidth - 180);
  const y = Math.min(e.clientY || e.touches?.[0]?.clientY || 100, window.innerHeight - 250);
  menu.style.left = x + 'px';
  menu.style.top = y + 'px';
  menu.classList.add('show');
}
document.addEventListener('click', () => document.getElementById('ctxMenu')?.classList.remove('show'));

async function ctxAction(action) {
  document.getElementById('ctxMenu').classList.remove('show');
  const t = S.ctxTarget;
  if (!t) return;
  switch(action) {
    case 'open':
      if (t.isDir) fmNavigate(t.path);
      else openFileInEditor(t.path, t.name);
      break;
    case 'edit':
      openFileInEditor(t.path, t.name);
      break;
    case 'rename':
      showModal('✏️ إعادة تسمية', '<div class="form-group"><label class="form-label">الاسم الجديد</label><input class="form-input" id="renameInput" value="' + t.name + '"></div><button class="btn btn-p" onclick="doRename()"><i class="fas fa-check"></i> تأكيد</button>');
      break;
    case 'download':
      window.open('/api/files/download?path=' + encodeURIComponent(t.path));
      break;
    case 'run':
      switchTab('terminal');
      const ext = t.name.split('.').pop().toLowerCase();
      let cmd = '';
      if (['py'].includes(ext)) cmd = 'python "' + t.path + '"';
      else if (['js'].includes(ext)) cmd = 'node "' + t.path + '"';
      else if (['sh','bash'].includes(ext)) cmd = 'bash "' + t.path + '"';
      else if (['php'].includes(ext)) cmd = 'php "' + t.path + '"';
      else cmd = '"' + t.path + '"';
      document.getElementById('termIn-' + S.activeTerm).value = cmd;
      document.getElementById('termIn-' + S.activeTerm).focus();
      break;
    case 'delete':
      if (confirm('هل أنت متأكد من حذف ' + t.name + '؟')) {
        try {
          const r = await fetch('/api/files/delete', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({path:t.path}) });
          const d = await r.json();
          if (d.success) { toast('تم الحذف', 'success'); fmRefresh(); }
          else toast(d.error || 'فشل الحذف', 'error');
        } catch(e) { toast('خطأ', 'error'); }
      }
      break;
  }
}
async function doRename() {
  const newName = document.getElementById('renameInput')?.value;
  if (!newName || !S.ctxTarget) return;
  try {
    const r = await fetch('/api/files/rename', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({path:S.ctxTarget.path, new_name:newName}) });
    const d = await r.json();
    if (d.success) { toast('تم التغيير', 'success'); closeModal(); fmRefresh(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
function showNewFolder() {
  showModal('📁 مجلد جديد', '<div class="form-group"><label class="form-label">اسم المجلد</label><input class="form-input" id="newFolderName" placeholder="مجلد جديد"></div><button class="btn btn-p" onclick="createNewFolder()"><i class="fas fa-check"></i> إنشاء</button>');
}
async function createNewFolder() {
  const name = document.getElementById('newFolderName')?.value;
  if (!name) return;
  try {
    const r = await fetch('/api/files/mkdir', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({path:S.fm.path, name:name}) });
    const d = await r.json();
    if (d.success) { toast('تم الإنشاء', 'success'); closeModal(); fmRefresh(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
function showNewFile() {
  showModal('📄 ملف جديد', '<div class="form-group"><label class="form-label">اسم الملف</label><input class="form-input" id="newFileName" placeholder="file.py"></div><button class="btn btn-p" onclick="createNewFile()"><i class="fas fa-check"></i> إنشاء</button>');
}
async function createNewFile() {
  const name = document.getElementById('newFileName')?.value;
  if (!name) return;
  try {
    const r = await fetch('/api/files/create', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({path:S.fm.path, name:name}) });
    const d = await r.json();
    if (d.success) { toast('تم الإنشاء', 'success'); closeModal(); fmRefresh(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}

// Upload
const uploadZone = document.getElementById('fmUploadZone');
uploadZone?.addEventListener('dragover', (e) => { e.preventDefault(); uploadZone.classList.add('dragover'); });
uploadZone?.addEventListener('dragleave', () => uploadZone.classList.remove('dragover'));
uploadZone?.addEventListener('drop', (e) => { e.preventDefault(); uploadZone.classList.remove('dragover'); uploadFiles(e.dataTransfer.files); });

async function uploadFiles(files) {
  if (!files.length) return;
  const prog = document.getElementById('uploadProgress');
  prog.style.display = 'block';
  let done = 0;
  for (const file of files) {
    prog.innerHTML = '<div class="upload-progress"><div style="display:flex;justify-content:space-between;margin-bottom:4px"><span>' + file.name + '</span><span>' + (done+1) + '/' + files.length + '</span></div><div class="progress-bar"><div class="progress-fill" style="width:0%"></div></div></div>';
    const fd = new FormData();
    fd.append('file', file);
    fd.append('path', S.fm.path);
    try {
      const xhr = new XMLHttpRequest();
      await new Promise((resolve, reject) => {
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) {
            const pct = Math.round(e.loaded / e.total * 100);
            prog.querySelector('.progress-fill').style.width = pct + '%';
          }
        };
        xhr.onload = () => { done++; resolve(); };
        xhr.onerror = reject;
        xhr.open('POST', '/api/files/upload');
        xhr.send(fd);
      });
    } catch(e) { toast('فشل رفع ' + file.name, 'error'); }
  }
  prog.style.display = 'none';
  toast('تم رفع ' + done + ' ملف', 'success');
  fmRefresh();
}

// Init files
fmNavigate('/');

// ═══════════════════════════════════════
//  EDITOR (Monaco)
// ═══════════════════════════════════════
let monacoReady = false;
require.config({ paths: { vs: 'https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.44.0/min/vs' } });
require(['vs/editor/editor.main'], function() {
  monaco.editor.defineTheme('elmodmen', {
    base: 'vs-dark',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': '#0a0e17',
      'editor.foreground': '#e2e8f0',
      'editorLineNumber.foreground': '#475569',
      'editorCursor.foreground': '#4f8ef7',
      'editor.selectionBackground': '#2d3a5266',
      'editor.lineHighlightBackground': '#1e293b44'
    }
  });
  S.editor.instance = monaco.editor.create(document.getElementById('monaco-editor'), {
    language: 'python', theme: 'elmodmen', fontSize: 13, fontFamily: "'JetBrains Mono', monospace",
    minimap: { enabled: false }, wordWrap: 'on', automaticLayout: true,
    scrollBeyondLastLine: false, padding: { top: 10 },
    lineNumbers: 'on', renderWhitespace: 'none'
  });
  monacoReady = true;
  document.getElementById('monaco-editor').style.display = 'none';
  S.editor.instance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, saveFile);
});

async function openFileInEditor(path, name) {
  switchTab('editor');
  // Check if already open
  const existing = S.editor.tabs.find(t => t.path === path);
  if (existing) { activateEditorTab(path); return; }
  try {
    const r = await fetch('/api/files/read?path=' + encodeURIComponent(path));
    const d = await r.json();
    if (d.error) { toast(d.error, 'error'); return; }
    S.editor.tabs.push({ path, name, content: d.content, lang: d.language });
    renderEditorTabs();
    activateEditorTab(path);
  } catch(e) { toast('خطأ في فتح الملف', 'error'); }
}
function renderEditorTabs() {
  const el = document.getElementById('editorTabs');
  el.innerHTML = S.editor.tabs.map(t =>
    '<div class="editor-tab' + (S.editor.active === t.path ? ' active' : '') + '" data-path="' + t.path + '" onclick="activateEditorTab(\'' + t.path.replace(/\\/g,'/').replace(/'/g,"\\'") + '\')"><span>' + t.name + '</span><span class="etab-x" onclick="event.stopPropagation();closeEditorTab(\'' + t.path.replace(/\\/g,'/').replace(/'/g,"\\'") + '\')">×</span></div>'
  ).join('');
}
function activateEditorTab(path) {
  S.editor.active = path;
  const tab = S.editor.tabs.find(t => t.path === path);
  if (!tab || !monacoReady) return;
  document.getElementById('monaco-editor').style.display = 'block';
  document.getElementById('editorEmpty').style.display = 'none';
  document.getElementById('editorToolbar').style.display = 'flex';
  if (!S.editor.models[path]) {
    const lang = tab.lang || 'text';
    S.editor.models[path] = monaco.editor.createModel(tab.content, lang);
  }
  S.editor.instance.setModel(S.editor.models[path]);
  document.getElementById('editorLang').textContent = tab.lang || 'text';
  renderEditorTabs();
  setTimeout(() => S.editor.instance.layout(), 100);
}
function closeEditorTab(path) {
  const idx = S.editor.tabs.findIndex(t => t.path === path);
  if (idx === -1) return;
  S.editor.tabs.splice(idx, 1);
  if (S.editor.models[path]) { S.editor.models[path].dispose(); delete S.editor.models[path]; }
  if (S.editor.active === path) {
    if (S.editor.tabs.length) activateEditorTab(S.editor.tabs[Math.max(0, idx - 1)].path);
    else {
      S.editor.active = null;
      document.getElementById('monaco-editor').style.display = 'none';
      document.getElementById('editorEmpty').style.display = 'flex';
      document.getElementById('editorToolbar').style.display = 'none';
    }
  }
  renderEditorTabs();
}
async function saveFile() {
  if (!S.editor.active || !monacoReady) return;
  const content = S.editor.instance.getValue();
  try {
    const r = await fetch('/api/files/save', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({path:S.editor.active, content:content}) });
    const d = await r.json();
    if (d.success) toast('تم الحفظ ✓', 'success');
    else toast(d.error || 'فشل الحفظ', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
async function analyzeCurrentFile() {
  if (!S.editor.active || !monacoReady) return;
  const content = S.editor.instance.getValue();
  const tab = S.editor.tabs.find(t => t.path === S.editor.active);
  toast('جارٍ التحليل...', 'info');
  try {
    const r = await fetch('/api/ai/analyze-file', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({content:content, filename:tab?.name || 'file'}) });
    const d = await r.json();
    showModal('🔍 تحليل الملف', '<div style="font-size:13px;line-height:1.8;white-space:pre-wrap;max-height:60vh;overflow-y:auto">' + (d.analysis || 'لا يوجد تحليل') + '</div>');
  } catch(e) { toast('فشل التحليل', 'error'); }
}
async function runCurrentFile() {
  if (!S.editor.active) return;
  await saveFile();
  const tab = S.editor.tabs.find(t => t.path === S.editor.active);
  const ext = tab?.name?.split('.').pop().toLowerCase();
  let cmd = '';
  if (ext === 'py') cmd = 'python "' + S.editor.active + '"';
  else if (ext === 'js') cmd = 'node "' + S.editor.active + '"';
  else if (ext === 'sh') cmd = 'bash "' + S.editor.active + '"';
  else if (ext === 'php') cmd = 'php "' + S.editor.active + '"';
  else { toast('نوع ملف غير مدعوم للتشغيل المباشر', 'info'); return; }
  switchTab('terminal');
  const r = await fetch('/api/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd, term_id:S.activeTerm}) });
  const d = await r.json();
  if (d.process_id) { S.terms[S.activeTerm].procId = d.process_id; S.terms[S.activeTerm].pid = d.pid; }
}

// ═══════════════════════════════════════
//  AI CHAT
// ═══════════════════════════════════════
const aiInput = document.getElementById('aiInput');
aiInput?.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendAI(); }
});
aiInput?.addEventListener('input', function() {
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 100) + 'px';
});

function quickAI(msg) { document.getElementById('aiInput').value = msg; sendAI(); }

async function sendAI() {
  const inp = document.getElementById('aiInput');
  const msg = inp.value.trim();
  if (!msg || S.ai.typing) return;
  inp.value = '';
  inp.style.height = 'auto';
  const modelSel = document.getElementById('aiModelSel')?.value || document.getElementById('aiModelSelMobile')?.value || 'chat';
  S.ai.history.push({ role: 'user', content: msg });
  appendAIMsg('user', msg);
  S.ai.typing = true;
  document.getElementById('aiTyping').style.display = 'flex';
  try {
    const r = await fetch('/api/ai/chat', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:msg, history:S.ai.history.slice(-10), model_type:modelSel}) });
    const d = await r.json();
    const reply = d.response || d.error || 'لا يوجد رد';
    S.ai.history.push({ role: 'assistant', content: reply });
    appendAIMsg('assistant', reply);
  } catch(e) {
    appendAIMsg('assistant', '⚠️ خطأ في الاتصال');
  } finally {
    S.ai.typing = false;
    document.getElementById('aiTyping').style.display = 'none';
  }
}
function appendAIMsg(role, content) {
  const el = document.getElementById('aiMessages');
  const div = document.createElement('div');
  div.className = 'ai-msg ' + role;
  const avatar = role === 'user' ? '<div class="ai-avatar u">' + '{{ session.username[0]|upper }}' + '</div>' : '<div class="ai-avatar a"><i class="fas fa-robot"></i></div>';
  // Simple markdown-ish rendering
  let html = content
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/```([\s\S]*?)```/g, '<pre>$1</pre>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>');
  div.innerHTML = avatar + '<div class="ai-bubble">' + html + '</div>';
  el.appendChild(div);
  el.scrollTop = el.scrollHeight;
}
function clearChat() {
  S.ai.history = [];
  document.getElementById('aiMessages').innerHTML = '<div class="ai-msg assistant"><div class="ai-avatar a"><i class="fas fa-robot"></i></div><div class="ai-bubble">مرحباً! أنا المساعد الذكي. كيف يمكنني مساعدتك؟</div></div>';
}

// ═══════════════════════════════════════
//  SETTINGS
// ═══════════════════════════════════════
async function toggleBot() {
  const btn = document.getElementById('botStartBtn');
  const dot = document.getElementById('botDot');
  const txt = document.getElementById('botStatusText');
  if (dot.classList.contains('running')) {
    const r = await fetch('/api/bot/stop', { method: 'POST' });
    const d = await r.json();
    toast(d.message, d.success ? 'success' : 'error');
  } else {
    const r = await fetch('/api/bot/start', { method: 'POST' });
    const d = await r.json();
    toast(d.message, d.success ? 'success' : 'error');
  }
  refreshBotStatus();
}
async function refreshBotStatus() {
  try {
    const r = await fetch('/api/bot/status');
    const d = await r.json();
    const dot = document.getElementById('botDot');
    const txt = document.getElementById('botStatusText');
    const pid = document.getElementById('botPidText');
    const btn = document.getElementById('botStartBtn');
    if (d.status === 'running') {
      dot.className = 'bot-dot running';
      txt.textContent = 'يعمل';
      pid.textContent = 'PID: ' + d.pid;
      btn.innerHTML = '<i class="fas fa-stop"></i> إيقاف';
      btn.className = 'btn btn-r btn-sm';
    } else {
      dot.className = 'bot-dot stopped';
      txt.textContent = 'متوقف';
      pid.textContent = '';
      btn.innerHTML = '<i class="fas fa-play"></i> تشغيل';
      btn.className = 'btn btn-g btn-sm';
    }
  } catch(e) {}
}
async function saveBotConfig() {
  const token = document.getElementById('botToken')?.value;
  try {
    const r = await fetch('/api/bot/config', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({token:token}) });
    const d = await r.json();
    toast(d.success ? 'تم الحفظ' : (d.error || 'فشل'), d.success ? 'success' : 'error');
  } catch(e) { toast('خطأ', 'error'); }
}

async function createBackup() {
  toast('جارٍ إنشاء نسخة احتياطية...', 'info');
  try {
    const r = await fetch('/api/backup/create', { method: 'POST' });
    const d = await r.json();
    if (d.success) toast('تم الإنشاء: ' + d.name + ' (' + d.size + ')', 'success');
    else toast(d.error || 'فشل', 'error');
    refreshBackups();
  } catch(e) { toast('خطأ', 'error'); }
}
async function refreshBackups() {
  try {
    const r = await fetch('/api/backup/list');
    const d = await r.json();
    const el = document.getElementById('backupsList');
    if (!d.length) { el.innerHTML = '<div style="padding:12px;text-align:center;color:var(--text3);font-size:12px">لا توجد نسخ</div>'; return; }
    el.innerHTML = d.map(b => '<div class="backup-item"><span>' + b.name + '</span><span style="color:var(--text3)">' + b.size + '</span><button class="btn btn-s btn-sm" onclick="window.open(\'/api/backup/download?name=' + b.name + '\')"><i class="fas fa-download"></i></button></div>').join('');
  } catch(e) {}
}

function showAddUser() {
  showModal('👤 إضافة مستخدم', '<div class="form-group"><label class="form-label">اسم المستخدم</label><input class="form-input" id="newUsername"></div><div class="form-group"><label class="form-label">كلمة المرور</label><input class="form-input" id="newUserPass" type="password"></div><button class="btn btn-p" onclick="addUser()"><i class="fas fa-check"></i> إضافة</button>');
}
async function addUser() {
  const u = document.getElementById('newUsername')?.value;
  const p = document.getElementById('newUserPass')?.value;
  if (!u || !p) { toast('أدخل البيانات', 'error'); return; }
  try {
    const r = await fetch('/api/users/add', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({username:u,password:p}) });
    const d = await r.json();
    if (d.success) { toast('تم الإضافة', 'success'); closeModal(); refreshUsers(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
async function refreshUsers() {
  try {
    const r = await fetch('/api/users/list');
    const d = await r.json();
    const el = document.getElementById('usersList');
    if (!Object.keys(d).length) { el.innerHTML = '<div style="padding:12px;text-align:center;color:var(--text3);font-size:12px">لا يوجد مستخدمون</div>'; return; }
    el.innerHTML = Object.entries(d).map(([u, info]) =>
      '<div class="backup-item"><span><i class="fas fa-user"></i> ' + u + '</span><button class="btn btn-r btn-sm" onclick="deleteUser(\'' + u + '\')"><i class="fas fa-trash"></i></button></div>'
    ).join('');
  } catch(e) {}
}
async function deleteUser(u) {
  if (!confirm('حذف المستخدم ' + u + '؟')) return;
  try {
    const r = await fetch('/api/users/delete', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({username:u}) });
    const d = await r.json();
    toast(d.success ? 'تم الحذف' : (d.error || 'فشل'), d.success ? 'success' : 'error');
    refreshUsers();
  } catch(e) { toast('خطأ', 'error'); }
}

function showChangePassword() {
  showModal('🔑 تغيير كلمة المرور', '<div class="form-group"><label class="form-label">كلمة المرور الجديدة</label><input class="form-input" id="newPass" type="password"></div><div class="form-group"><label class="form-label">تأكيد كلمة المرور</label><input class="form-input" id="confirmPass" type="password"></div><button class="btn btn-p" onclick="changePassword()"><i class="fas fa-check"></i> تغيير</button>');
}
async function changePassword() {
  const p = document.getElementById('newPass')?.value;
  const c = document.getElementById('confirmPass')?.value;
  if (!p || p !== c) { toast('كلمات المرور غير متطابقة', 'error'); return; }
  try {
    const r = await fetch('/api/settings/password', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({password:p}) });
    const d = await r.json();
    if (d.success) { toast('تم التغيير', 'success'); closeModal(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
function showCloudflare() {
  showModal('☁️ نفق Cloudflare', '<div class="form-group"><label class="form-label">المنفذ</label><input class="form-input" id="cfPort" value="5000"></div><div class="form-group"><label class="form-label">التوكن (اختياري)</label><input class="form-input" id="cfToken" placeholder="اختياري"></div><button class="btn btn-p" onclick="startCF()"><i class="fas fa-cloud"></i> إنشاء نفق</button><div id="cfUrl" style="margin-top:10px;font-size:13px"></div>');
}
async function startCF() {
  const port = document.getElementById('cfPort')?.value;
  const token = document.getElementById('cfToken')?.value;
  try {
    const r = await fetch('/api/cloudflare/start', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({port:port,token:token}) });
    const d = await r.json();
    toast(d.message, d.success ? 'success' : 'error');
  } catch(e) { toast('خطأ', 'error'); }
}
socket.on('cloudflare_url', (d) => {
  const el = document.getElementById('cfUrl');
  if (el) el.innerHTML = '<a href="' + d.url + '" target="_blank" style="color:var(--green);word-break:break-all">' + d.url + '</a>';
  toast('تم إنشاء الرابط!', 'success');
});

function showAddJob() {
  showModal('⏰ مهمة مجدولة', '<div class="form-group"><label class="form-label">الأمر</label><input class="form-input" id="jobCmd"></div><div class="form-group"><label class="form-label">التكرار</label><select class="form-input" id="jobType"><option value="minutes">كل X دقيقة</option><option value="hours">كل X ساعة</option><option value="seconds">كل X ثانية</option></select></div><div class="form-group"><label class="form-label">القيمة</label><input class="form-input" id="jobVal" type="number" value="5"></div><button class="btn btn-p" onclick="addJob()"><i class="fas fa-check"></i> إضافة</button>');
}
async function addJob() {
  const cmd = document.getElementById('jobCmd')?.value;
  const type = document.getElementById('jobType')?.value;
  const val = document.getElementById('jobVal')?.value;
  if (!cmd) return;
  try {
    const r = await fetch('/api/scheduler/add', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({command:cmd,interval_type:type,interval_value:parseInt(val)}) });
    const d = await r.json();
    if (d.success) { toast('تم الإضافة', 'success'); closeModal(); }
    else toast(d.error || 'فشل', 'error');
  } catch(e) { toast('خطأ', 'error'); }
}

// Init settings
refreshBotStatus();
refreshBackups();
refreshUsers();
// Sync model selectors
document.getElementById('aiModelSel')?.addEventListener('change', function(){ document.getElementById('aiModelSelMobile').value = this.value; });
document.getElementById('aiModelSelMobile')?.addEventListener('change', function(){ document.getElementById('aiModelSel').value = this.value; });
// Bot log
socket.on('bot_log', (d) => { console.log('[Bot]', d.line); });
</script>
</body>
</html>'''

# ═══════════════════════════════════════════
#  FLASK ROUTES
# ═══════════════════════════════════════════
@app.route('/')
@login_required
def index():
    return render_template_string(MAIN_TEMPLATE, logo_url=PROFILE_IMAGE_URL)

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        owner_cfg = load_config(OWNER_CONFIG_FILE, DEFAULT_OWNER_CONFIG)
        if username == owner_cfg['username'] and password_hash == owner_cfg['password_hash']:
            session['username'] = username
            session['role'] = 'owner'
            session.permanent = True
            return redirect(url_for('index'))
        users = load_users()
        if username in users and users[username].get('password_hash') == password_hash:
            session['username'] = username
            session['role'] = 'user'
            session.permanent = True
            return redirect(url_for('index'))
        error = 'اسم المستخدم أو كلمة المرور غير صحيحة'
    return render_template_string(LOGIN_TEMPLATE, error=error)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ── API: Stats ──
@app.route('/api/stats')
@login_required
def api_stats():
    return jsonify(get_system_stats())

@app.route('/api/ports')
@login_required
def api_ports():
    return jsonify(get_open_ports())

@app.route('/api/processes')
@login_required
def api_processes():
    procs = {}
    for pid, info in running_processes.items():
        procs[pid] = {
            'name': info['name'], 'pid': info['pid'],
            'user': info['user'], 'started': info['started'],
            'cwd': info['cwd']
        }
    return jsonify(procs)

# ── API: Run commands ──
@app.route('/api/run', methods=['POST'])
@login_required
def api_run():
    data = request.json
    command = data.get('command', '')
    cwd = data.get('cwd') or get_current_user_dir()
    term_id = data.get('term_id', 'main')
    if not command:
        return jsonify({'error': 'لا يوجد أمر'}), 400
    process_id, pid = run_process(command, cwd=cwd, term_id=term_id)
    return jsonify({'process_id': process_id, 'pid': pid})

@app.route('/api/process/stop', methods=['POST'])
@login_required
def api_process_stop():
    data = request.json
    process_id = data.get('process_id')
    if process_id in running_processes:
        proc = running_processes[process_id]['process']
        try:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except:
                proc.kill()
            if process_id in running_processes:
                del running_processes[process_id]
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)})
    return jsonify({'error': 'العملية غير موجودة'})

@app.route('/api/process/input', methods=['POST'])
@login_required
def api_process_input():
    data = request.json
    process_id = data.get('process_id')
    input_text = data.get('input', '')
    if process_id in running_processes:
        proc = running_processes[process_id]['process']
        try:
            proc.stdin.write(input_text + '\n')
            proc.stdin.flush()
            return jsonify({'success': True})
        except Exception as e:
            return jsonify({'error': str(e)})
    return jsonify({'error': 'العملية غير موجودة'})

# ── API: Files ──
@app.route('/api/files')
@login_required
def api_files():
    path = request.args.get('path', '/')
    base = get_current_user_dir()
    if not base:
        return jsonify({'error': 'غير مصرح'}), 403
    if path == '/' or not path:
        full_path = base
    else:
        full_path = safe_path(base, path)
        if not full_path:
            return jsonify({'error': 'مسار غير صالح'}), 400
    if not os.path.exists(full_path):
        return jsonify({'error': 'المسار غير موجود'}), 404
    items = []
    try:
        for name in os.listdir(full_path):
            fp = os.path.join(full_path, name)
            info = get_file_info(fp)
            if info:
                # Convert absolute path to relative for frontend
                info['path'] = '/' + os.path.relpath(fp, base).replace('\\', '/')
                items.append(info)
    except PermissionError:
        return jsonify({'error': 'لا توجد صلاحية'}), 403
    rel_path = '/' + os.path.relpath(full_path, base).replace('\\', '/')
    if rel_path == '/.':
        rel_path = '/'
    return jsonify({'path': rel_path, 'items': items})

@app.route('/api/files/read')
@login_required
def api_files_read():
    path = request.args.get('path', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path or not os.path.isfile(full_path):
        return jsonify({'error': 'الملف غير موجود'}), 404
    if not is_text_file(full_path):
        return jsonify({'error': 'ليس ملف نصي'}), 400
    try:
        with open(full_path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
        return jsonify({
            'content': content,
            'language': get_language_from_ext(full_path),
            'name': os.path.basename(full_path)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/save', methods=['POST'])
@login_required
def api_files_save():
    data = request.json
    path = data.get('path', '')
    content = data.get('content', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path:
        return jsonify({'error': 'مسار غير صالح'}), 400
    try:
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/upload', methods=['POST'])
@login_required
def api_files_upload():
    if 'file' not in request.files:
        return jsonify({'error': 'لا يوجد ملف'}), 400
    file = request.files['file']
    path = request.form.get('path', '/')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path:
        return jsonify({'error': 'مسار غير صالح'}), 400
    os.makedirs(full_path, exist_ok=True)
    filename = secure_filename(file.filename) or 'uploaded_file'
    dest = os.path.join(full_path, filename)
    # Handle duplicates
    counter = 1
    name, ext = os.path.splitext(filename)
    while os.path.exists(dest):
        dest = os.path.join(full_path, f"{name}_{counter}{ext}")
        counter += 1
    try:
        file.save(dest)
        return jsonify({'success': True, 'filename': os.path.basename(dest)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/download')
@login_required
def api_files_download():
    path = request.args.get('path', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path or not os.path.exists(full_path):
        return jsonify({'error': 'الملف غير موجود'}), 404
    if os.path.isdir(full_path):
        # Zip directory
        zip_path = os.path.join(UPLOADS_TEMP, f"download_{int(time.time())}.zip")
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(full_path):
                for f in files:
                    fp = os.path.join(root, f)
                    zf.write(fp, os.path.relpath(fp, full_path))
        return send_file(zip_path, as_attachment=True,
                        download_name=os.path.basename(full_path) + '.zip')
    return send_file(full_path, as_attachment=True)

@app.route('/api/files/delete', methods=['POST'])
@login_required
def api_files_delete():
    data = request.json
    path = data.get('path', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path or not os.path.exists(full_path):
        return jsonify({'error': 'غير موجود'}), 404
    try:
        if os.path.isdir(full_path):
            shutil.rmtree(full_path)
        else:
            os.remove(full_path)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/rename', methods=['POST'])
@login_required
def api_files_rename():
    data = request.json
    path = data.get('path', '')
    new_name = data.get('new_name', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path or not os.path.exists(full_path):
        return jsonify({'error': 'غير موجود'}), 404
    new_path = os.path.join(os.path.dirname(full_path), secure_filename(new_name))
    try:
        os.rename(full_path, new_path)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/mkdir', methods=['POST'])
@login_required
def api_files_mkdir():
    data = request.json
    path = data.get('path', '/')
    name = data.get('name', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path:
        return jsonify({'error': 'مسار غير صالح'}), 400
    dir_path = os.path.join(full_path, secure_filename(name))
    try:
        os.makedirs(dir_path, exist_ok=True)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/files/create', methods=['POST'])
@login_required
def api_files_create():
    data = request.json
    path = data.get('path', '/')
    name = data.get('name', '')
    base = get_current_user_dir()
    full_path = safe_path(base, path)
    if not full_path:
        return jsonify({'error': 'مسار غير صالح'}), 400
    file_path = os.path.join(full_path, secure_filename(name))
    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('')
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ── API: Deps ──
@app.route('/api/deps/check', methods=['POST'])
@login_required
def api_deps_check():
    data = request.json
    directory = data.get('directory', '/')
    base = get_current_user_dir()
    full_path = safe_path(base, directory) if directory != '/' else base
    if not full_path:
        full_path = base
    deps = check_deps_files(full_path)
    return jsonify({'deps': deps})

# ── API: AI ──
@app.route('/api/ai/chat', methods=['POST'])
@login_required
def api_ai_chat():
    data = request.json
    message = data.get('message', '')
    history = data.get('history', [])
    model_type = data.get('model_type', 'chat')
    messages = [{"role": "system", "content": AI_SYSTEM_PROMPT}]
    for h in history[-8:]:
        messages.append({"role": h['role'], "content": h['content']})
    if not any(m['content'] == message for m in messages):
        messages.append({"role": "user", "content": message})
    response = ai_call(messages, model_type=model_type)
    return jsonify({'response': response})

@app.route('/api/ai/analyze-file', methods=['POST'])
@login_required
def api_ai_analyze_file():
    data = request.json
    content = data.get('content', '')
    filename = data.get('filename', 'file')
    result = analyze_file_with_ai(content, filename)
    return jsonify({'analysis': result})

@app.route('/api/ai/analyze-console', methods=['POST'])
@login_required
def api_ai_analyze_console():
    data = request.json
    output = data.get('output', '')
    result = analyze_console_with_ai(output)
    return jsonify({'analysis': result})

@app.route('/api/ai/discover-deps', methods=['POST'])
@login_required
def api_ai_discover_deps():
    data = request.json
    directory = data.get('directory', '/')
    base = get_current_user_dir()
    full_path = safe_path(base, directory) if directory != '/' else base
    if not full_path:
        full_path = base
    files_info = []
    try:
        for name in os.listdir(full_path):
            fp = os.path.join(full_path, name)
            if os.path.isfile(fp) and is_text_file(fp):
                try:
                    with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read(1000)
                    files_info.append(f"--- {name} ---\n{content}\n")
                except:
                    pass
        if not files_info:
            return jsonify({'result': 'لم يتم العثور على ملفات للتحليل'})
    except:
        return jsonify({'result': 'خطأ في قراءة المجلد'})
    result = discover_deps_with_ai('\n'.join(files_info[:10]))
    return jsonify({'result': result})

# ── API: Bot ──
@app.route('/api/bot/start', methods=['POST'])
@owner_required
def api_bot_start():
    success, msg = start_bot_process()
    return jsonify({'success': success, 'message': msg})

@app.route('/api/bot/stop', methods=['POST'])
@owner_required
def api_bot_stop():
    success, msg = stop_bot_process()
    return jsonify({'success': success, 'message': msg})

@app.route('/api/bot/status')
@login_required
def api_bot_status():
    status, pid = get_bot_status()
    return jsonify({'status': status, 'pid': pid})

@app.route('/api/bot/config', methods=['POST'])
@owner_required
def api_bot_config():
    data = request.json
    bot_cfg = load_config(BOT_CONFIG_FILE, DEFAULT_BOT_CONFIG)
    if 'token' in data:
        bot_cfg['token'] = data['token']
    save_config(BOT_CONFIG_FILE, bot_cfg)
    return jsonify({'success': True})

# ── API: Backup ──
@app.route('/api/backup/create', methods=['POST'])
@owner_required
def api_backup_create():
    success, name, size = create_backup()
    return jsonify({'success': success, 'name': name, 'size': size})

@app.route('/api/backup/list')
@owner_required
def api_backup_list():
    backups = []
    try:
        for f in sorted(os.listdir(BACKUPS_DIR), reverse=True):
            fp = os.path.join(BACKUPS_DIR, f)
            if os.path.isfile(fp):
                backups.append({
                    'name': f,
                    'size': format_size(os.path.getsize(fp)),
                    'date': datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M')
                })
    except:
        pass
    return jsonify(backups)

@app.route('/api/backup/download')
@owner_required
def api_backup_download():
    name = request.args.get('name', '')
    fp = os.path.join(BACKUPS_DIR, secure_filename(name))
    if os.path.exists(fp):
        return send_file(fp, as_attachment=True)
    return jsonify({'error': 'غير موجود'}), 404

# ── API: Users ──
@app.route('/api/users/list')
@owner_required
def api_users_list():
    return jsonify(load_users())

@app.route('/api/users/add', methods=['POST'])
@owner_required
def api_users_add():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '')
    if not username or not password:
        return jsonify({'error': 'بيانات ناقصة'}), 400
    users = load_users()
    if username in users:
        return jsonify({'error': 'المستخدم موجود'}), 400
    users[username] = {
        'password_hash': hashlib.sha256(password.encode()).hexdigest(),
        'created_at': datetime.now().isoformat(),
        'role': 'user'
    }
    save_users(users)
    get_user_dir(username)
    return jsonify({'success': True})

@app.route('/api/users/delete', methods=['POST'])
@owner_required
def api_users_delete():
    data = request.json
    username = data.get('username', '')
    users = load_users()
    if username in users:
        del users[username]
        save_users(users)
        user_dir = os.path.join(USERS_DIR, username)
        if os.path.exists(user_dir):
            shutil.rmtree(user_dir, ignore_errors=True)
        return jsonify({'success': True})
    return jsonify({'error': 'المستخدم غير موجود'}), 404

# ── API: Settings ──
@app.route('/api/settings/password', methods=['POST'])
@login_required
def api_settings_password():
    data = request.json
    password = data.get('password', '')
    if not password:
        return jsonify({'error': 'كلمة المرور فارغة'}), 400
    if is_owner():
        owner_cfg = load_config(OWNER_CONFIG_FILE, DEFAULT_OWNER_CONFIG)
        owner_cfg['password_hash'] = hashlib.sha256(password.encode()).hexdigest()
        save_config(OWNER_CONFIG_FILE, owner_cfg)
    else:
        users = load_users()
        username = session['username']
        if username in users:
            users[username]['password_hash'] = hashlib.sha256(password.encode()).hexdigest()
            save_users(users)
    return jsonify({'success': True})

# ── API: Cloudflare ──
@app.route('/api/cloudflare/start', methods=['POST'])
@owner_required
def api_cloudflare_start():
    data = request.json
    port = data.get('port', 5000)
    token = data.get('token')
    success, msg = start_cloudflare_tunnel(port, token)
    return jsonify({'success': success, 'message': msg})

# ── API: Scheduler ──
@app.route('/api/scheduler/add', methods=['POST'])
@owner_required
def api_scheduler_add():
    data = request.json
    jobs_data = load_scheduled_jobs()
    jobs_data['jobs'].append({
        'command': data.get('command', ''),
        'interval_type': data.get('interval_type', 'minutes'),
        'interval_value': data.get('interval_value', 5),
        'cwd': data.get('cwd', BASE_DIR),
        'enabled': True,
        'created_at': datetime.now().isoformat()
    })
    save_scheduled_jobs(jobs_data)
    setup_scheduler()
    return jsonify({'success': True})

# ── Error handlers ──
@app.errorhandler(RequestEntityTooLarge)
def too_large(e):
    return jsonify({'error': 'الملف كبير جداً (الحد الأقصى 250MB)'}), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'غير موجود'}), 404

# ═══════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════
if __name__ == '__main__':
    print("=" * 50)
    print("  ELMODMEN VPS Panel v9.0")
    print("  http://0.0.0.0:5000")
    print("=" * 50)
    setup_scheduler()
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
