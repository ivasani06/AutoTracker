import pymysql
pymysql.install_as_MySQLdb()

class Config:
    SECRET_KEY = "autotracker-secret"
    SQLALCHEMY_DATABASE_URI = "mysql+pymysql://root@localhost:3306/autotracker"
    SQLALCHEMY_TRACK_MODIFICATIONS = False