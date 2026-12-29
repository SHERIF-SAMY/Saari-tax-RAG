"""An answer that code can prove wrong must never reach the user."""
import pytest

from saari.answering.verify import Rejected, calculate, check
from saari.text import numbers, said

law = [{'n': 1, 'unit': 'a', 'cite': 'مادة 42', 'doc': 'x', 'pages': [2], 'facts': [], 'sentences': [
           'تفرض ضريبة بسعر ٢,٥٪ وبغير أى تخفيض على إجمالى قيمة التصرف', 'ويلتزم المتصرف بسداد الضريبة خلال ستين يوما']},
       {'n': 2, 'unit': 'b', 'cite': 'مادة 10', 'doc': 'y', 'pages': [1], 'facts': [], 'sentences': [
           'للمشروعات التى يبلغ حجم أعمالها خمسمائة ألف جنيه ويقل عن مليوني جنيه']}]
asked = 'بعت شقة بـ 3 مليون جنيه'
good = {'action': 'answer', 'answer': 'حوالي {calc1} جنيه [1.1]، خلال 60 يوم [1.2].', 'calculations': [{'expression': '3000000 * 2.5 / 100'}]}
WRONG = {
    'invented source': {'answer': 'حوالي {calc1} جنيه [7.1].'},
    'invented sentence': {'answer': 'حوالي {calc1} جنيه [1.9].'},
    'fact that was not given': {'answer': 'حوالي {calc1} جنيه [1.0].'},
    'mark without a sentence': {'answer': 'حوالي {calc1} جنيه [1].'},
    'answer without a source': {'answer': 'حوالي {calc1} جنيه.'},
    'wrong rate in the words': {'answer': 'بنسبة 10%، حوالي {calc1} جنيه [1.1].'},
    'wrong number of days': {'answer': 'حوالي {calc1} جنيه خلال 90 يوم [1.2].'},
    'wrong amount in words': {'answer': 'حوالي {calc1} جنيه، يعني تسعين ألف [1.1].'},
    'number from a source that is not cited': {'answer': 'حوالي {calc1} جنيه لو أقل من 500 ألف [1.1].'},
    'rate from nowhere': {'calculations': [{'expression': '3000000 * 0.14'}]},
    'amount from nowhere': {'calculations': [{'expression': '4000000 * 0.025'}]},
    'code in a calculation': {'calculations': [{'expression': '__import__("os").getcwd()'}]},
    'amount called a rate': {'answer': 'ضريبة بنسبة {calc1} جنيه [1.1].'},
    'result without a currency': {'answer': 'الضريبة هي {calc1} من قيمة البيع [1.1].'},
    'rate without a percent sign': {'answer': 'بنسبة 2.5 [1.1]، يعني {calc1} جنيه.'},
    'rate without a unit in English': {'answer': 'At a rate of 2.5 you pay EGP {calc1} [1.1].'},
    'period without a unit': {'answer': 'حوالي {calc1} جنيه، خلال 60 من تاريخ البيع [1.2].'},
    'period without a unit at the end': {'answer': 'Pay {calc1} EGP within 60 [1.2].'},
    'brackets that are not a mark': {'answer': 'عليك {calc1} جنيه [question] [1.1].'},
    'Arabic unit in an English answer': {'answer': 'You pay a tax of about {calc1} EGP within 60 يوم of the date of the sale [1.2].'},
    'English sentence in an Arabic answer': {'answer': 'عليك ضريبة تصرفات عقارية حوالي {calc1} جنيه على بيع الشقة [1.1]. Result is approximate and has no fees.'},
    'letters of another alphabet': {'answer': 'عليك {calc1} جنيه خصма [1.1].'},
    'result not shown': {'answer': 'عليك ضريبة [1.1].'},
}


def test_good_answers():
    done = check(good, law, asked)
    assert done['answer'] == 'حوالي 75,000 جنيه [1]، خلال 60 يوم [1].' and done['calculations'][0]['result'] == 75000
    assert done['citations'][0]['quotes'] == law[0]['sentences'], 'the quote is our own text'
    assert check({**good, 'calculations': [{'expression': '3000000*0.025'}]}, law, asked)['answer'] == done['answer']
    assert check({'action': 'answer', 'answer': 'نعم [1.1, 2.1].'}, law, asked)['answer'] == 'نعم [1][2].'
    assert check({'action': 'answer', 'answer': 'من 500 ألف لـ 2 مليون، والشروط ثلاثة [٢.١].'}, law, asked)['citations'][0]['n'] == 2
    assert check({'action': 'decline', 'answer': 'مش موجود في المصادر.'}, law, asked)['citations'] == []
    assert 1200000 in numbers('ببيع بحوالي مليون و200 ألف') and 2500000 in numbers('about EGP 2.5 million')
    assert numbers('(٠,٢٥) فى الألف') >= {0.25} and 40000 in numbers('عليا 40 ألف جنيه')
    assert said('لا يجاوز عشرين مليون جنيه') >= {20, 20e6} and 25 in said('خمسة وعشرين يوما')
    assert 2500 in said('ألفان وخمسمائة جنيه') and 150 in said('مائة وخمسين') and said('ستين يوما وعشرة أيام') >= {60, 10}
    assert 50e9 in numbers('عن ٥٠ مليار جنيه') and 10e9 in numbers('at least 10 billion')
    assert calculate('40000 + min(65000, 40000)') == 80000 and calculate('1200000 * 0.5%') == 6000
    late = [{**law[0], 'facts': ['DEADLINE CLOSED: from 2025-02-13 to 2025-08-12']}]
    assert check({'action': 'answer', 'answer': 'لا، قفل في 12/8/2025 [1.0].'}, late, asked)['citations'][0]['facts'] == late[0]['facts']


@pytest.mark.parametrize('text', ['بنسبة ٢,٥٪ [1.1] يعني {calc1} جنيه', 'نسبة 2.5 في المائة، يعني **{calc1}** جنيه [1.1]', 'بسعر (٢,٥) فى الألف، {calc1} جنيه [1.1]',
                                  'EGP {calc1} at a rate of 2.5 percent, within 60 days [1.2]', 'خلال 60 يوما، {calc1} جنيه [1.2]',
                                  'بالنسبة للـ 3 مليون، عليك {calc1} جنيه [1.1]', 'خلال 60 (ستين) يوم، {calc1} جنيه [1.2]',
                                  'You pay about {calc1} EGP on the form (إقرارات) [1.1]'])
def test_right_units_are_accepted(text):
    assert check({**good, 'answer': text}, law, asked)


@pytest.mark.parametrize('name', WRONG)
def test_wrong_answer_is_rejected(name):
    with pytest.raises(Rejected):
        check({**good, **WRONG[name]}, law, asked)


def test_suggestions_are_cleaned_and_never_reject_the_answer():
    reply = {'action': 'answer', 'answer': 'من 500 ألف لـ 2 مليون [2.1].', 'suggestions': ['متى أسدد؟ [1.1]', 'متى أسدد؟', 'هل الضريبة 77%؟', ' ', 'أين؟', 'كيف؟', 'لماذا؟']}
    assert check(reply, law, asked)['suggestions'] == ['متى أسدد؟', 'أين؟', 'كيف؟']
    assert check({**reply, 'action': 'decline', 'answer': 'غير مذكور.'}, law, asked)['suggestions'] == []


@pytest.mark.parametrize('name', ['profile', 'the saved profile', 'الملف الشخصي', 'ملفك المحفوظ'])
def test_the_profile_is_not_a_source_but_does_not_spoil_a_real_mark(name):
    assert check({**good, 'answer': f'حوالي {{calc1}} جنيه [1.1, {name}].'}, law, asked)['answer'] == 'حوالي 75,000 جنيه [1].'
    with pytest.raises(Rejected):
        check({**good, 'answer': f'حوالي {{calc1}} جنيه [{name}].'}, law, asked)
