import os, asyncio, time
import httpx
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
OWNER=int(os.environ['OWNER_ID'])
TOKEN=os.environ['BOT_TOKEN']
META=os.getenv('IG_ACCESS_TOKEN','')
ACCOUNT=os.getenv('IG_ACCOUNT_ID','')
VERSION=os.getenv('META_API_VERSION','v23.0')
state={'recipient':'','message':'','delay':60,'duration':60,'pending':None,'task':None,'sent':0}
keys=[['المستلم','الرسالة'],['الفاصل الزمني','المدة'],['تشغيل','إيقاف'],['الحالة']]
keyboard=ReplyKeyboardMarkup(keys,resize_keyboard=True)
async def start(u,c):
 if u.effective_user.id!=OWNER or u.effective_chat.type!='private': return
 await u.message.reply_text('لوحة التحكم. الإرسال مرة واحدة لكل تشغيل إلى محادثة مؤهلة.',reply_markup=keyboard)
async def send(chat):
 try:
  await asyncio.sleep(state['delay'])
  async with httpx.AsyncClient(timeout=20) as client:
   r=await client.post(f'https://graph.instagram.com/{VERSION}/{ACCOUNT}/messages',headers={'Authorization':f'Bearer {META}'},json={'recipient':{'id':state['recipient']},'message':{'text':state['message']}})
  if r.is_success:
   state['sent']+=1
   await chat.send_message('تم الإرسال.')
  else: await chat.send_message(f'رفض Meta الطلب (HTTP {r.status_code}). لم تتم إعادة المحاولة.')
 except asyncio.CancelledError: raise
 except Exception: await chat.send_message('تعذر الإرسال. تحقق من الاتصال والإعدادات.')
 finally: state['task']=None
async def handle(u,c):
 if u.effective_user.id!=OWNER or u.effective_chat.type!='private': return
 t=u.message.text.strip(); reply=u.message.reply_text
 fields={'المستلم':'recipient','الرسالة':'message','الفاصل الزمني':'delay','المدة':'duration'}
 if t=='إيقاف':
  state['pending']=None
  if state['task']: state['task'].cancel()
  await reply('تم طلب الإيقاف. لا يمكن استرجاع رسالة أرسلت بالفعل.'); return
 if t=='الحالة':
  await reply(f"الربط: {'مهيأ' if META and ACCOUNT else 'غير مهيأ'}\nالمستلم: {state['recipient'] or 'غير محدد'}\nالتأخير: {state['delay']} ثانية\nالمدة: {state['duration']} ثانية\nالمرسل: {state['sent']}\nالحالة: {'نشط' if state['task'] else 'متوقف'}"); return
 if state['task']: await reply('أوقف المهمة قبل تعديل الإعدادات.'); return
 if t in fields:
  state['pending']=fields[t]; await reply('أرسل القيمة. المستلم يجب أن يكون Instagram-scoped ID وليس اليوزر. الأوقات بالثواني.'); return
 if t=='تشغيل':
  state['pending']=None
  if not all([META,ACCOUNT,state['recipient'],state['message']]): await reply('أكمل الربط والمستلم والرسالة.'); return
  if state['delay']>state['duration']: await reply('التأخير أكبر من المدة.'); return
  state['task']=asyncio.create_task(send(u.effective_chat)); await reply('تمت جدولة رسالة واحدة.'); return
 p=state['pending']
 if not p: await reply('اختر زرًا.'); return
 if p in ('delay','duration'):
  if not t.isdecimal() or not 1<=int(t)<=86400: await reply('أدخل عددًا من 1 إلى 86400.'); return
  t=int(t)
 elif p=='recipient' and not t.isdecimal(): await reply('أدخل المعرف الرقمي للمحادثة.'); return
 elif p=='message' and not 1<=len(t)<=1000: await reply('الرسالة من 1 إلى 1000 حرف.'); return
 state[p]=t; state['pending']=None; await reply('تم تحديث الإعداد.')
app=Application.builder().token(TOKEN).build()
app.add_handler(CommandHandler('start',start)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,handle))
app.run_polling(drop_pending_updates=True)
