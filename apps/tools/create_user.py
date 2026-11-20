#!/usr/bin/env python3
"""创建或重置登录账号。

用法：
  /opt/lss-venv/bin/python tools/create_user.py --username taoge          # 交互输入密码
  /opt/lss-venv/bin/python tools/create_user.py --username taoge --password 'xxx'
  /opt/lss-venv/bin/python tools/create_user.py --username taoge --disable
"""
import argparse
import getpass
import sys
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPS))

from shared import auth, db  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description='创建/重置登录账号')
    parser.add_argument('--username', required=True)
    parser.add_argument('--password')
    parser.add_argument('--role', default='owner')
    parser.add_argument('--disable', action='store_true', help='停用账号')
    args = parser.parse_args()

    username = args.username.strip()
    if not username or len(username) > 64:
        print('用户名不合法')
        return 2

    if args.disable:
        with db.cursor() as cur:
            cur.execute("UPDATE app_user SET status='disabled' WHERE username=%s", (username,))
            affected = cur.rowcount
        print('已停用 %s，影响 %d 行' % (username, affected))
        return 0 if affected else 1

    password = args.password
    if not password:
        password = getpass.getpass('输入密码（不会回显）：')
        again = getpass.getpass('再输一次：')
        if password != again:
            print('两次输入不一致')
            return 2
    if len(password) < 8:
        print('密码至少 8 位')
        return 2

    password_hash = auth.hash_password(password)
    with db.cursor() as cur:
        cur.execute('SELECT id FROM app_user WHERE username=%s', (username,))
        row = cur.fetchone()
        if row:
            cur.execute(
                "UPDATE app_user SET password_hash=%s, status='active' WHERE id=%s",
                (password_hash, row['id']),
            )
            print('已重置密码：%s（id=%d）' % (username, row['id']))
        else:
            cur.execute(
                'INSERT INTO app_user (username, password_hash, role) VALUES (%s,%s,%s)',
                (username, password_hash, args.role),
            )
            print('已创建账号：%s（id=%d）' % (username, cur.lastrowid))
    return 0


if __name__ == '__main__':
    sys.exit(main())
