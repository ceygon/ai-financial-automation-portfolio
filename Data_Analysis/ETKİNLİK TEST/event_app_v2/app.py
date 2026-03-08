from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
import secrets

app = Flask(__name__)
app.secret_key = 'secretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
db = SQLAlchemy(app)

@app.route('/testmail')
def test_mail():
    try:
        msg = Message("Test Mail", recipients=["ceyhungonul@gmail.com"])
        msg.body = "Bu bir test e-postasıdır."
        mail.send(msg)
        return "Mail gönderildi!"
    except Exception as e:
        return f"Hata oluştu: {e}"


# Mail ayarları (örnek Gmail SMTP)
app.config.update(
    MAIL_SERVER='smtp.gmail.com',
    MAIL_PORT=587,
    MAIL_USE_TLS=True,
    MAIL_USERNAME='ceyhungonul@gmail.com',
    MAIL_PASSWORD='tvha egkx ceyv thjg',  # örnek Gmail uygulama şifresi
    MAIL_DEFAULT_SENDER='ceyhungonul@gmail.com'
)


mail = Mail(app)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    buyer_email = db.Column(db.String(100))
    seller_email = db.Column(db.String(100))
    status = db.Column(db.String(20), default='pending')  # pending, confirmed
    code = db.Column(db.String(20), nullable=True)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/notify', methods=['POST'])
def notify():
    buyer = request.form['buyer_email']
    seller = request.form['seller_email']
    txn = Transaction(buyer_email=buyer, seller_email=seller)
    db.session.add(txn)
    db.session.commit()
    flash("Satıcıya bildirim gönderildi.")
    return redirect(url_for('index'))

@app.route('/seller/<email>')
def seller_dashboard(email):
    txns = Transaction.query.filter_by(seller_email=email, status='pending').all()
    return render_template('seller_dashboard.html', txns=txns)

@app.route('/confirm/<int:txn_id>', methods=['POST'])
def confirm(txn_id):
    txn = Transaction.query.get(txn_id)
    txn.status = 'confirmed'
    txn.code = secrets.token_hex(4).upper()
    db.session.commit()

    # Mail gönder
    msg = Message("Etkinlik Kodunuz", recipients=[txn.buyer_email])
    msg.body = f"Etkinlik onaylandı. Kodunuz: {txn.code}"
    mail.send(msg)

    flash("Kod başarıyla gönderildi.")
    return redirect(url_for('seller_dashboard', email=txn.seller_email))

@app.route('/buyer/<email>')
def buyer_dashboard(email):
    txns = Transaction.query.filter_by(buyer_email=email).all()
    return render_template('buyer_dashboard.html', txns=txns)

if __name__ == '__main__':
    app.run(debug=True)