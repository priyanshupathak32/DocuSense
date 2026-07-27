from flask import Blueprint , request , jsonify
from werkzeug.security import generate_password_hash , check_password_hash
from flask_jwt_extended import create_access_token
from app import db , limiter
from app.models import User
from flask_limiter.util import get_remote_address

auth_bp = Blueprint('auth', __name__) # creates a blueprint named auth

@auth_bp.route('/register' , methods = ['POST'])
@limiter.limit("10/hour", key_func=get_remote_address)
def register():
    data = request.get_json() # reads the JSON body the client sends
    email = data.get('email')
    password = data.get('password')

    if User.query.filter_by(email=email).first(): # checks if email already exists in DB
        return jsonify({"error": "Email already exists"}) , 409 # conflict with exixting data
    
    hashed = generate_password_hash(password) # hashes the password before storing
    user = User(email=email , password_hash = hashed)
    db.session.add(user)
    db.session.commit() # stages the new row and writes it to DB
    
    return jsonify({"message": "User created"}) , 201 # HTTP status for "resource created"


@auth_bp.route('/login' , methods = ['POST'])
@limiter.limit("10/minute", key_func=get_remote_address)
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    user = User.query.filter_by(email=email).first() # looks for a user with the given email

    if not user or not check_password_hash(user.password_hash , password): # hashes the incoming password and compares; never compares plain text
        return jsonify({"error": "Invalid email or password"}) , 401 # HTTP status for unauthorized
    
    token = create_access_token(identity=str(user.id)) # creates a JWT token with the user's ID as the identity backed into the payload
    return jsonify({"token": token}) , 200