from flask import Flask, render_template, request, redirect, session, send_file
from flask_sqlalchemy import SQLAlchemy
import cv2
import numpy as np
import os
import pandas as pd
from datetime import datetime
from io import BytesIO

app = Flask(__name__)
app.secret_key = "waste-management-system-final-2026"
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///waste_final.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    account = db.Column(db.String(20), unique=True)
    pwd = db.Column(db.String(20))
    role = db.Column(db.String(10))

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(20))
    addr = db.Column(db.String(100))
    location = db.Column(db.String(50))
    kind = db.Column(db.String(20))
    time = db.Column(db.String(50))
    status = db.Column(db.String(20))
    worker = db.Column(db.String(20), default="")
    score = db.Column(db.Integer, default=0)

class Knowledge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100))
    content = db.Column(db.Text)

class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(200))

def classify(img_path):
    img = cv2.imread(img_path)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    avg_bright = np.mean(hsv[:,:,2])
    avg_s = np.mean(hsv[:,:,1])
    if avg_bright < 60:
        return "厨余垃圾（湿垃圾）"
    elif avg_s > 80 and avg_bright > 100:
        return "可回收物"
    elif avg_bright > 180:
        return "其他垃圾（干垃圾）"
    else:
        return "有害垃圾"

def gen_frames():
    cap = cv2.VideoCapture(0)
    while True:
        ret, frame = cap.read()
        if not ret: break
        res = classify(frame)
        cv2.putText(frame, res, (30,50), cv2.FONT_HERSIMPLEX,1,(0,255,0),2)
        ret, buf = cv2.imencode('.jpg', frame)
        yield (b'--frame\r\nContent-Type: images/jpeg\r\n\r\n' + buf.tobytes() + b'\r\n')

@app.route('/video_feed')
def video_feed():
    return app.response_class(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/')
def login():
    nt = Notice.query.all()
    return render_template('login.html', notices=nt)

@app.route('/reg')
def reg():
    return render_template('reg.html')

@app.route('/do_reg', methods=['POST'])
def do_reg():
    account = request.form['account']
    pwd = request.form['pwd']
    role = request.form['role']
    if User.query.filter_by(account=account).first():
        return "账号已存在"
    u = User(account=account, pwd=pwd, role=role)
    db.session.add(u)
    db.session.commit()
    return redirect('/')

@app.route('/check', methods=['POST'])
def check():
    account = request.form['account']
    pwd = request.form['pwd']
    u = User.query.filter_by(account=account, pwd=pwd).first()
    if not u: return "账号或密码错误"
    session['user'] = account
    session['role'] = u.role
    if u.role == 'admin': return redirect('/admin/index')
    if u.role == 'worker': return redirect('/worker/index')
    return redirect('/user/index')

@app.route('/user/index')
def user_index():
    if session.get('role')!='user':return redirect('/')
    nt=Notice.query.all()
    return render_template('user/index.html',user=session['user'],notices=nt)

@app.route('/user/recognize',methods=['GET','POST'])
def user_recognize():
    if session.get('role')!='user':return redirect('/')
    res,img=None,None
    if request.method=='POST':
        file=request.files['img']
        if file:
            fn=datetime.now().strftime("%Y%m%d%H%M%S")+".jpg"
            path=os.path.join(app.config['UPLOAD_FOLDER'],fn)
            file.save(path)
            res=classify(path)
            img=fn
    return render_template('user/recognize.html',res=res,img=img)

@app.route('/user/camera')
def user_camera():
    if session.get('role')!='user':return redirect('/')
    return render_template('user/camera.html')

@app.route('/user/order',methods=['GET','POST'])
def user_order():
    if session.get('role')!='user':return redirect('/')
    if request.method=='POST':
        addr=request.form['addr']
        loc=request.form['location']
        kind=request.form['kind']
        time=request.form['time']
        o=Order(user=session['user'],addr=addr,location=loc,kind=kind,time=time,status="待接单")
        db.session.add(o)
        db.session.commit()
        return redirect('/user/myorder')
    return render_template('user/order.html')

@app.route('/user/myorder')
def user_myorder():
    if session.get('role')!='user':return redirect('/')
    orders=Order.query.filter_by(user=session['user']).all()
    return render_template('user/myorder.html',list=orders)

@app.route('/user/score/<int:id>',methods=['POST'])
def user_score(id):
    o=Order.query.get(id)
    o.score=int(request.form['score'])
    db.session.commit()
    return redirect('/user/myorder')

@app.route('/worker/index')
def worker_index():
    if session.get('role')!='worker':return redirect('/')
    return render_template('worker/index.html',user=session['user'])

@app.route('/worker/tasks')
def worker_tasks():
    if session.get('role')!='worker':return redirect('/')
    tasks=Order.query.filter_by(status="待接单").all()
    my=Order.query.filter_by(worker=session['user']).all()
    return render_template('worker/tasks.html',tasks=tasks,my=my)

@app.route('/worker/take/<int:id>')
def worker_take(id):
    o=Order.query.get(id)
    o.status="已接单"
    o.worker=session['user']
    db.session.commit()
    return redirect('/worker/tasks')

@app.route('/worker/finish/<int:id>')
def worker_finish(id):
    o=Order.query.get(id)
    o.status="已完成"
    db.session.commit()
    return redirect('/worker/tasks')

@app.route('/admin/index')
def admin_index():
    if session.get('role')!='admin':return redirect('/')
    uc=User.query.count()
    oc=Order.query.count()
    wc=User.query.filter_by(role='worker').count()
    return render_template('admin/index.html',uc=uc,oc=oc,wc=wc)

@app.route('/admin/orders')
def admin_orders():
    orders=Order.query.all()
    return render_template('admin/orders.html',list=orders)

@app.route('/admin/export')
def admin_export():
    orders=Order.query.all()
    data=[]
    for o in orders:
        data.append({'用户':o.user,'地址':o.addr,'类型':o.kind,'状态':o.status,'回收员':o.worker,'评分':o.score})
    df=pd.DataFrame(data)
    io=BytesIO()
    with pd.ExcelWriter(io,engine='openpyxl')as w:
        df.to_excel(w,index=False)
    io.seek(0)
    return send_file(io,mimetype='application/vnd.ms-excel',download_name='orders.xlsx')

@app.route('/admin/knowledge')
def admin_knowledge():
    ks=Knowledge.query.all()
    return render_template('admin/knowledge.html',list=ks)

@app.route('/admin/add_know',methods=['POST'])
def add_know():
    t=request.form['title']
    c=request.form['content']
    db.session.add(Knowledge(title=t,content=c))
    db.session.commit()
    return redirect('/admin/knowledge')

@app.route('/admin/notice')
def admin_notice():
    ns=Notice.query.all()
    return render_template('admin/notice.html',list=ns)

@app.route('/admin/add_notice',methods=['POST'])
def add_notice():
    c=request.form['content']
    db.session.add(Notice(content=c))
    db.session.commit()
    return redirect('/admin/notice')

@app.route('/knowledge')
def knowledge():
    ks=Knowledge.query.all()
    return render_template('knowledge.html',list=ks)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(account='admin').first():
            db.session.add(User(account='user',pwd='123',role='user'))
            db.session.add(User(account='worker',pwd='123',role='worker'))
            db.session.add(User(account='admin',pwd='123',role='admin'))
            db.session.add(Notice(content="欢迎使用智能垃圾分类回收平台"))
            db.session.commit()
    # 👇 只改这一行！线上部署必须这样写！
    app.run(debug=False, host='0.0.0.0', port=5000)
