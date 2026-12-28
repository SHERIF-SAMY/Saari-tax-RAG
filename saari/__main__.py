"""Talk to Saari in the terminal. Usage: python -m saari ["question"] | --sessions | --session ID

With a question, it answers once. Without one, it opens a chat. Chats are kept, so --session carries on with an old one.
"""
import argparse

from saari.chats import Chats
from saari.service import Assistant

USER = 'local'  # there is no login in the terminal


def show(result):
    print(f"\n{result['answer']}\n")
    for c in result['citations']:
        print(f"[{c['n']}] {c['cite']}، صفحة {'، '.join(map(str, c['pages']))}")
        for quote in c['quotes']:
            print(f'    "{quote}"')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('question', nargs='*')
    parser.add_argument('--sessions', action='store_true')
    parser.add_argument('--session')
    args = parser.parse_args()
    chats = Chats()
    if args.sessions:
        for s in chats.sessions(USER):
            print(f"{s['id']}  {s['created_at']:%Y-%m-%d %H:%M}  {s['title']}")
        raise SystemExit
    if args.session:
        for m in chats.messages(USER, args.session):
            print(f"\n> {m['question']}\n{m['answer']}" + (f"\nخدمة العملاء: {m['support_answer']}" if m['support_answer'] else ''))
    saari, session = Assistant(chats), args.session or chats.start(USER)
    question = ' '.join(args.question)
    while question := question or input('\n> ').strip():
        result = saari.reply(USER, session, question)
        show(result)
        if args.question:
            break
        if result['offer_support'] and input('أحوّل سؤالك لخدمة العملاء؟ (y/n) ').strip().lower() in ('y', 'yes', 'اه', 'أه', 'ايوه', 'أيوه', 'نعم'):
            print(f"اتحول، رقم الطلب {chats.hand_off(USER, result['message'])}. الرد هيظهر في نفس المحادثة.")
        question = ''
