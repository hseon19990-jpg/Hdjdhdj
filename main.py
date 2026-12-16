import os, asyncio, time, io, traceback, json
from datetime import datetime, timezone
from instagrapi import Client
import re
import sys
from importlib.metadata import version, PackageNotFoundError

def package_version(name):
 try: return version(name)
 except PackageNotFoundError: return "not installed"
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
OWNER=int(os.environ['OWNER_ID'])
TOKEN=os.environ['BOT_TOKEN']
USERNAME=os.getenv('IG_USERNAME','')
PASSWORD=os.getenv('IG_PASSWORD','')

class DeliveryError(Exception):
 def __init__(self, stage):
  self.stage=stage
  super().__init__(stage)

def deliver(recipient, message):
 stage="client_init"
 try:
  client=Client()
  stage="login"
  client.login(USERNAME,PASSWORD)
  stage="recipient_lookup"
  uid=client.user_id_from_username(recipient)
  stage="send"
  client.direct_send(message,user_ids=[uid])
 except Exception as exc:
  raise DeliveryError(stage) from exc
DATA=os.path.join(os.getenv('DATA_DIR','/data'),'state.json')
SAVED=('recipient','message','delay','duration','sent')
state={'recipient':'','message':'','delay':60,'duration':60,'pending':None,'task':None,'sent':0}
try: state.update({k:v for k,v in json.load(open(DATA)).items() if k in SAVED})
except Exception: pass
def save():
 try:
  os.makedirs(os.path.dirname(DATA),exist_ok=True)
  json.dump({k:state[k] for k in SAVED},open(DATA,'w'),ensure_ascii=False)
 except Exception: pass
keys=[['المستلم','الرسالة'],['الفاصل الزمني','المدة'],['تشغيل','إيقاف'],['الحالة']]
keyboard=ReplyKeyboardMarkup(keys,resize_keyboard=True)
async def start(u,c):
 if u.effective_user.id!=OWNER or u.effective_chat.type!='private': return
 await u.message.reply_text('لوحة التحكم. الإرسال مرة واحدة لكل تشغيل إلى مستلم موافق على تلقي الرسالة.',reply_markup=keyboard)
async def report(chat, exc, stage="telegram"):
 # Never serialize exception messages, locals, request bodies or credentials.
 cause=exc.__cause__ or exc
 stage=getattr(exc,"stage",stage)
 frames=traceback.extract_tb(cause.__traceback__)
 lines=["Instagram Sender diagnostic report",datetime.now(timezone.utc).isoformat(),f"Stage: {stage}",f"Exception type: {type(cause).__name__}",f"Instagram credentials configured: {bool(USERNAME and PASSWORD)}","Stack locations (no source or local values):"]
 lines.extend([f"Python: {sys.version.split()[0]}", f"instagrapi: {package_version('instagrapi')}", f"requests: {package_version('requests')}", f"pycryptodomex: {package_version('pycryptodomex')}", f"pycryptodome: {package_version('pycryptodome')}"])
 if isinstance(cause, TypeError):
  detail=str(cause)
  for pattern, label in [("NoneType", "Unexpected None value"), ("not subscriptable", "Non-subscriptable value"), ("indices must be integers", "Unexpected index type"), ("unexpected keyword argument", "Unexpected keyword argument"), ("required positional argument", "Missing positional argument")]:
   if pattern in detail: lines.append(f"Error category: {label}")
 lines.extend(f"{os.path.basename(f.filename)}:{f.lineno} in {f.name}" for f in frames)
 data=io.BytesIO(("\n".join(lines)+"\n").encode("utf-8"))
 await chat.send_document(document=data,filename="error_report.txt",caption="أرسل هذا الملف لتشخيص الخطأ.")

async def on_error(update, context):
 if isinstance(update, Update) and update.effective_user and update.effective_user.id==OWNER and update.effective_chat and update.effective_chat.type=="private":
  try: await report(update.effective_chat,context.error)
  except Exception: pass

async def send(chat):
 try:
  await asyncio.sleep(state['delay'])
  state['sending']=True
  await asyncio.to_thread(deliver,state['recipient'],state['message'])
  state['sent']+=1; save()
  await chat.send_message('تم الإرسال.')
 except asyncio.CancelledError: raise
 except Exception as exc:
  try:
   await chat.send_message('تعذر الإرسال. سيتم إرسال تقرير الخطأ.')
   await report(chat,exc)
  except Exception:
   print('Diagnostic delivery failed',flush=True)
 finally: state['task']=None; state['sending']=False
async def handle(u,c):
 if u.effective_user.id!=OWNER or u.effective_chat.type!='private': return
 t=u.message.text.strip(); reply=u.message.reply_text
 fields={'المستلم':'recipient','الرسالة':'message','الفاصل الزمني':'delay','المدة':'duration'}
 if t=='إيقاف':
  state['pending']=None
  if state['task']: state['task'].cancel() if not state.get('sending') else None
  await reply('تم طلب الإيقاف. لا يمكن إلغاء طلب إرسال بدأ بالفعل أو استرجاع رسالة أرسلت.'); return
 if t=='الحالة':
  await reply(f"الربط: {'مهيأ' if USERNAME and PASSWORD else 'غير مهيأ'}\nالمستلم: {state['recipient'] or 'غير محدد'}\nالتأخير: {state['delay']} ثانية\nالمدة: {state['duration']} ثانية\nالمرسل: {state['sent']}\nالحالة: {'نشط' if state['task'] else 'متوقف'}"); return
 if state['task']: await reply('أوقف المهمة قبل تعديل الإعدادات.'); return
 if t in fields:
  state['pending']=fields[t]; await reply('أرسل القيمة. المستلم هو يوزر إنستغرام. الأوقات بالثواني.'); return
 if t=='تشغيل':
  state['pending']=None
  if not all([USERNAME,PASSWORD,state['recipient'],state['message']]): await reply('أكمل الربط والمستلم والرسالة.'); return
  if state['delay']>state['duration']: await reply('التأخير أكبر من المدة.'); return
  state['task']=asyncio.create_task(send(u.effective_chat)); await reply('تمت جدولة رسالة واحدة.'); return
 p=state['pending']
 if not p: await reply('اختر زرًا.'); return
 if p in ('delay','duration'):
  if not t.isdecimal() or not 1<=int(t)<=86400: await reply('أدخل عددًا من 1 إلى 86400.'); return
  t=int(t)
 elif p=='recipient':
  t=t.lstrip('@')
  if not re.fullmatch(r'[A-Za-z0-9._]{1,30}',t): await reply('أدخل يوزر صالحًا.'); return
 elif p=='message' and not 1<=len(t)<=1000: await reply('الرسالة من 1 إلى 1000 حرف.'); return
 state[p]=t; state['pending']=None; save(); await reply('تم تحديث الإعداد.')
app=Application.builder().token(TOKEN).build()
app.add_handler(CommandHandler('start',start)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,handle))
app.add_error_handler(on_error)
app.run_polling(drop_pending_updates=True)
