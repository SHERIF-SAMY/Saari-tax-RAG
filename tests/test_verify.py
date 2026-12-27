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
    assert 50e9 in numbers('عن ٥٠ مليار جنيه') and 10e9 in numbers('at least 10 billion')
    assert calculate('40000 + min(65000, 40000)') == 80000 and calculate('1200000 * 0.5%') == 6000
    late = [{**law[0], 'facts': ['DEADLINE CLOSED: from 2025-02-13 to 2025-08-12']}]
    assert check({'action': 'answer', 'answer': 'لا، قفل في 12/8/2025 [1.0].'}, late, asked)['citations'][0]['facts'] == late[0]['facts']


@pytest.mark.parametrize('name', WRONG)
def test_wrong_answer_is_rejected(name):
    with pytest.raises(Rejected):
        check({**good, **WRONG[name]}, law, asked)
