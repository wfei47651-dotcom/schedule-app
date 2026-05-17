"""纯标准库版课表服务 - 无外部依赖，可部署到PythonAnywhere"""
from flask import Flask, request, render_template_string
import requests, re, uuid, base64, urllib.parse, json, datetime
from bs4 import BeautifulSoup
import hashlib, os

app = Flask(__name__)
SSO_BASE = 'http://szxy.cqtbi.edu.cn'
JW_BASE = 'https://jwgl.cqtbi.edu.cn:81'

# RSA加密 - 纯Python实现 (PKCS1 v1.5)
PUBLIC_KEY_N = int("C0965C268ADDB5412F664131B7472D69608389C5F7D4B98253C9728E2C861399064CBD610A0124A13178C74F3A2053EA0DE4B6505F61C26723FDEA690E79766F8299E347DC4A96DAF62A7747E11E926DCA9BACD597DAAF7EB9A802833D4C505F236610ECC2231631898B76CE37DEA5E909714171B0386AF204633B23723939C9", 16)
PUBLIC_KEY_E = 65537

def rsa_encrypt_pure(password):
    """纯Python RSA加密"""
    pw_int = int.from_bytes(password.encode('utf-8'), 'big')
    encrypted = pow(pw_int, PUBLIC_KEY_E, PUBLIC_KEY_N)
    return base64.b64encode(encrypted.to_bytes(256, 'big')).decode()

def login(username, password):
    """SSO登录 - 验证码需手动输入"""
    s = requests.Session()
    s.headers['User-Agent'] = 'Mozilla/5.0'
    cb = base64.b64encode('https://jwgl.cqtbi.edu.cn/Logon.do?method=toCqgszy'.encode()).decode()
    s.get(f'{SSO_BASE}/oaservice/ssoLogin.html?callback={cb}')
    return s

def do_login(session, username, password, captcha):
    """执行登录"""
    check_id = str(uuid.uuid4()).replace('-', '')[:32]
    # 获取验证码图片
    r = session.get(f'{SSO_BASE}/oaservice/OAServices!createVertifyCode.do?checkId={check_id}')
    # 注意: 无法OCR，需要用户手动输入

def parse_schedule(session):
    r = session.get(f'{JW_BASE}/jsxsd/xskb/xskb_list.do')
    soup = BeautifulSoup(r.text, 'html.parser')
    tables = soup.find_all('table')
    if not tables: return {}
    grid = tables[0]
    rows = grid.find_all('tr')
    DAYS = ['周一','周二','周三','周四','周五','周六','周日']
    SLOTS = ['08:00-10:20','10:30-12:00','14:00-16:20','16:30-18:00','19:00-20:30']
    result = {d: [] for d in DAYS}
    for si, row in enumerate(rows[1:6]):
        cells = row.find_all('td')
        if len(cells) < 7: continue
        for col in range(7):
            raw = cells[col].get_text(strip=True)
            if len(raw) < 5: continue
            summary = raw.split('------')[0]
            for part in re.split(r'[-]{3,}', summary):
                part = part.strip()
                if len(part) < 3: continue
                wm = re.search(r'(\d[\d,\-]*?)\(周\)', part)
                if wm:
                    weeks = wm.group(1)
                    name = part[:wm.start()].strip()
                    loc = part[wm.end():].strip()[:80]
                    idx = loc.find('【');
                    if idx > 0: loc = loc[:idx].strip()
                else:
                    name, weeks, loc = part, '', ''
                result[DAYS[col]].append({
                    'name':name,'weeks':weeks,'location':loc,'slot':SLOTS[si]
                })
    return result

LOGIN_PAGE = '''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>课表查询</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:Arial;background:linear-gradient(135deg,#667eea,#764ba2);min-height:100vh;display:flex;align-items:center;justify-content:center}
.card{background:#fff;border-radius:14px;padding:24px;width:340px;box-shadow:0 10px 40px rgba(0,0,0,.2)}
h2{text-align:center;color:#333;margin-bottom:3px}
.sub{text-align:center;color:#999;font-size:12px;margin-bottom:14px}
input{width:100%;padding:10px;margin:6px 0;border:1px solid #ddd;border-radius:8px;font-size:14px}
.btn{width:100%;padding:12px;background:#667eea;color:#fff;border:none;border-radius:8px;font-size:15px;cursor:pointer;margin-top:4px}
.btn:active{background:#5a6fd6}
.err{color:#c33;font-size:12px;text-align:center;margin-top:6px}
.captcha-row{display:flex;gap:8px;align-items:center}
.captcha-row img{height:40px;border-radius:6px;border:1px solid #ddd;cursor:pointer}
.captcha-row input{flex:1}
</style></head><body>
<div class="card">
<h2>课表查询</h2>
<p class="sub">重庆工商职业学院</p>
<form method="post">
<input type="text" name="username" placeholder="学号 (如 2403327)" required autofocus>
<input type="password" name="password" placeholder="密码" required>
<div class="captcha-row">
<img id="captchaImg" src="/captcha" onclick="this.src='/captcha?'+Date.now()" alt="验证码">
<input type="text" name="captcha" placeholder="验证码" required maxlength="4" autocomplete="off">
</div>
<button class="btn" type="submit">查 询 课 表</button>
</form>
{% if error %}<p class="err">{{ error }}</p>{% endif %}
</div></body></html>'''

SCHEDULE_HTML = '''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>课表</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:Arial;background:#fff;padding:2px;-webkit-text-size-adjust:none}
.header{display:flex;align-items:center;justify-content:space-between;padding:6px 8px;background:#1976D2;color:#fff;position:sticky;top:0;z-index:9}
.header h2{font-size:14px;text-align:center;flex:1}
.header button{background:none;border:1px solid #fff;color:#fff;padding:4px 10px;border-radius:12px;font-size:12px;cursor:pointer}
.header a{color:#fff;font-size:11px;text-decoration:none}
table{border-collapse:collapse;width:100%;table-layout:fixed;font-size:10px}
th,td{border:1px solid #ccc;padding:2px 1px;text-align:center;vertical-align:top;word-break:break-all}
th{background:#e3f2fd;font-weight:bold;font-size:9px;padding:4px 1px}
.today-col{background:#fff8e1!important}
.slot-label{background:#f5f5f5;font-size:9px;line-height:1.4;width:46px;white-space:pre-line}
.cell{font-size:8px;line-height:1.3;padding:2px 1px}
.course{display:block;padding:1px 0}
.c-name{font-weight:bold;color:#333}
.c-loc{color:#888;font-size:7px}
.wk-selector{display:flex;gap:2px;padding:4px 2px;overflow-x:auto;background:#f0f2f5}
.wk-btn{padding:4px 7px;border-radius:8px;border:none;background:#fff;font-size:10px;cursor:pointer;white-space:nowrap}
.wk-btn.active{background:#1976D2;color:#fff}
</style></head><body>
<div class="header">
<button onclick="changeWeek(-1)">◀</button>
<h2 id="title"></h2>
<button onclick="changeWeek(1)">▶</button>
<a href="/">退出</a>
</div>
<div class="wk-selector" id="weeks"></div>
<table><tr><th></th>'''

# 存储session (内存中, 重启丢失)
sessions = {}

@app.route('/captcha')
def captcha():
    """获取SSO验证码图片"""
    s = requests.Session()
    s.headers['User-Agent'] = 'Mozilla/5.0'
    cb = base64.b64encode('https://jwgl.cqtbi.edu.cn/Logon.do?method=toCqgszy'.encode()).decode()
    s.get(f'{SSO_BASE}/oaservice/ssoLogin.html?callback={cb}')

    sess_id = str(uuid.uuid4())[:8]
    sessions[sess_id] = s

    check_id = str(uuid.uuid4()).replace('-', '')[:32]
    s.captcha_check_id = check_id
    r = s.get(f'{SSO_BASE}/oaservice/OAServices!createVertifyCode.do?checkId={check_id}')

    from flask import make_response
    resp = make_response(r.content)
    resp.headers['Content-Type'] = r.headers.get('Content-Type', 'image/jpeg')
    resp.set_cookie('sess_id', sess_id)
    return resp

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        username = request.form.get('username','').strip()
        password = request.form.get('password','').strip()
        captcha_code = request.form.get('captcha','').strip()
        sess_id = request.cookies.get('sess_id', '')

        if not username or not password:
            return render_template_string(LOGIN_PAGE, error='请输入学号和密码')

        session = sessions.get(sess_id)
        if not session:
            return render_template_string(LOGIN_PAGE, error='验证码过期，请刷新重试')

        # 完成登录
        check_id = getattr(session, 'captcha_check_id', str(uuid.uuid4()).replace('-','')[:32])
        r = session.post(f'{SSO_BASE}/oaservice/OAServices!loginCheck.do', data={
            'des': '1', 'user_code': username, 'pwd': rsa_encrypt_pure(password),
            'checkId': check_id, 'checkcode': captcha_code
        })
        result = r.json()

        if not result.get('success'):
            msg = result.get('msg', '登录失败')
            return render_template_string(LOGIN_PAGE, error=msg)

        ticket = result['ticket']
        session.get(f'https://jwgl.cqtbi.edu.cn/Logon.do?method=toCqgszy&PORTAL_TICKET={urllib.parse.quote(ticket)}', allow_redirects=True)

        schedule = parse_schedule(session)
        sessions.pop(sess_id, None)

        DAYS = ['周一','周二','周三','周四','周五','周六','周日']
        now = datetime.datetime.now()
        today_idx = now.weekday()
        mon = now - datetime.timedelta(days=today_idx)

        h = SCHEDULE_HTML
        for di, d in enumerate(DAYS):
            tc = 'today-col' if di == today_idx else ''
            h += f'<th class="{tc}" id="hd{di}">{d}<br></th>'
        h += '</tr>'

        SLOTS_LABEL = ['第一大节\n08:00-10:20','第二大节\n10:30-12:00','第三大节\n14:00-16:20','第四大节\n16:30-18:00','第五大节\n19:00-20:30']
        slot_times = ['08:00-10:20','10:30-12:00','14:00-16:20','16:30-18:00','19:00-20:30']
        for si in range(5):
            h += '<tr>'
            h += f'<td class="slot-label">{SLOTS_LABEL[si]}</td>'
            for di in range(7):
                tc = 'today-col' if di == today_idx else ''
                h += f'<td class="cell {tc}" id="c{si}_{di}"></td>'
            h += '</tr>'

        h += '''</table><script>
var DATA = ''' + json.dumps(schedule, ensure_ascii=False) + ''';
var SLOTS = ''' + json.dumps(slot_times) + ''';
var CW = 11;
function inWeek(weeks, wk){
    if(!weeks) return true;
    return weeks.split(",").some(function(p){
        p=p.trim(); var m=p.match(/^(\\d+)-(\\d+)$/);
        if(m) return parseInt(m[1])<=wk && wk<=parseInt(m[2]);
        return parseInt(p)==wk;
    });
}
function render(wk){
    document.getElementById("title").textContent="第"+wk+"周 2025-2026-2 | ''' + username + '''";
    var D=["周一","周二","周三","周四","周五","周六","周日"];
    var n=new Date(),ti=(n.getDay()+6)%7,mon=new Date(n.getFullYear(),n.getMonth(),n.getDate()-ti);
    for(var di=0;di<7;di++){
        var dt=new Date(mon.getTime()+(di+(wk-11)*7)*86400000);
        var ds=(dt.getMonth()+1)+"/"+dt.getDate();
        var hd=document.getElementById("hd"+di);
        if(hd) hd.innerHTML=D[di]+"<br>"+ds;
        if(hd) hd.className=(wk==11&&di==ti?"today-col":"");
    }
    for(var si=0;si<5;si++){for(var di=0;di<7;di++){
        var c=document.getElementById("c"+si+"_"+di);if(!c)continue;
        c.innerHTML="";c.className="cell"+(wk==11&&di==ti?" today-col":"");
        var courses=DATA[D[di]]||[];
        courses.forEach(function(cs){
            if(cs.slot==SLOTS[si] && inWeek(cs.weeks,wk)){
                var div=document.createElement("div");div.className="course";
                div.innerHTML='<div class="c-name">'+cs.name+'</div>'+
                    (cs.location?'<div class="c-loc">'+cs.location+'</div>':'');
                c.appendChild(div);
            }
        });
    }}
    var btns=document.querySelectorAll(".wk-btn");
    btns.forEach(function(b){b.classList.toggle("active",parseInt(b.textContent)==wk);});
    CW=wk;
}
function changeWeek(d){render(Math.max(1,Math.min(20,CW+d)));}
var ws=document.getElementById("weeks");
for(var w=1;w<=20;w++){
    var b=document.createElement("button");b.className="wk-btn"+(w==11?" active":"");
    b.textContent=w;b.onclick=function(n){return function(){render(n);}}(w);ws.appendChild(b);
}
render(11);
</script></body></html>'''
        return h

    return render_template_string(LOGIN_PAGE, error='')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
