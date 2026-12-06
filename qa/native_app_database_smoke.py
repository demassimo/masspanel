"""Collision/rollback checks only in the isolated native fixture VM."""
import importlib.machinery
import os
import socket
import subprocess

assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1'
helper=importlib.machinery.SourceFileLoader('fixture_helper','/usr/local/libexec/masspanel-helper').load_module()
def sql(value):
    return subprocess.check_output(['mariadb','--batch','--skip-column-names'],input=value,text=True).strip()
name='mp_rollback_fixture';user='mp_rollback_fixture'
assert sql(f"SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='{name}'")== '0'
assert sql(f"SELECT COUNT(*) FROM mysql.user WHERE User='{user}'")=='0'
try:
    sql(f'CREATE DATABASE `{name}`;CREATE TABLE `{name}`.sentinel(value INT);INSERT INTO `{name}`.sentinel VALUES(42);')
    created={}
    try:helper.create_application_database(name,user,'Synthetic_test_password',created)
    except SystemExit:pass
    else:raise AssertionError('Database collision unexpectedly succeeded')
    helper.rollback_application_database(name,user,created)
    assert sql(f'SELECT value FROM `{name}`.sentinel')=='42'
    sql(f"DROP DATABASE `{name}`;CREATE USER '{user}'@'localhost' IDENTIFIED BY 'Synthetic_test_password';")
    created={}
    try:helper.create_application_database(name,user,'Synthetic_test_password',created)
    except SystemExit:pass
    else:raise AssertionError('User collision unexpectedly succeeded')
    helper.rollback_application_database(name,user,created)
    assert sql(f"SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='{name}'")=='0'
    assert sql(f"SELECT COUNT(*) FROM mysql.user WHERE User='{user}'")=='1'
    print('EXISTING_DATABASE_AND_USER_PRESERVED; NEW_DATABASE_ROLLED_BACK')
finally:
    sql(f"DROP DATABASE IF EXISTS `{name}`;DROP USER IF EXISTS '{user}'@'localhost';")
