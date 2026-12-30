"""The words of the tables in EVALUATION.ar.md. The numbers come from the English table, so the two versions cannot differ."""
import re

WORDS = {
    # heads
    'Part': 'الجزء', 'Measure': 'المقياس', 'Result': 'النتيجة', 'Engine': 'الموديل', 'Pages': 'الصفحات', 'Numbers found, text pages': 'أرقام صحيحة، صفحات النص',
    'Numbers found, tables': 'أرقام صحيحة، الجداول', 'Pages with every number right': 'صفحات كل أرقامها صحيحة', 'Two readings': 'القراءتان',
    'Pages with an error in one of them': 'صفحات فيها خطأ في إحداهما', 'Errors found by comparing': 'أخطاء كشفتها المقارنة', 'Pages a person must open': 'صفحات يفتحها إنسان',
    'Way to split': 'طريقة التقسيم', 'Chunks': 'عدد الـ chunks', 'Words in a chunk': 'كلمات الـ chunk', 'Quotes that stay whole': 'نصوص بقيت كاملة',
    'Chunks with one article only': 'فيه مادة واحدة فقط', 'Method': 'الطريقة', 'formal Arabic': 'فصحى', 'everyday Arabic': 'عامية', 'English': 'إنجليزي', 'follow-up': 'متابعة',
    'Change': 'التغيير', 'Metric': 'المقياس', 'Points': 'الفرق بالنقاط', '95% interval': 'فترة الـ 95%', 'Questions better / worse': 'أسئلة تحسنت وأسئلة ساءت', 'Clear difference': 'فرق واضح؟',
    'Step': 'الخطوة', 'Questions': 'الأسئلة', 'Some needed source': 'وصل مصدر مطلوب', 'Every needed source (questions)': 'وصلت كل المصادر (أسئلة)', 'Sources sent': 'مصادر أُرسلت',
    'Run': 'تشغيل', 'What changed': 'ما الذي تغير', 'Right action': 'القرار الصحيح', 'A needed source is cited': 'استشهد بمصدر مطلوب', 'Sum right': 'الحسبة صحيحة',
    'Refused when it must': 'رفض ما يجب رفضه', 'Refused for nothing': 'رفض بلا سبب', 'Replies rejected by the checks': 'ردود رفضها الكود', 'Seconds P50 / P95': 'الثواني P50 / P95',
    'Version': 'النسخة', 'Right answers (95% interval)': 'إجابات صحيحة (فترة الـ 95%)', 'Incomplete': 'ناقصة', 'Wrong': 'خطأ', 'Relevant': 'في الموضوع',
    'Model and thinking': 'الموديل والتفكير', 'Cost of 1,000 questions': 'تكلفة 1,000 سؤال', 'Kind of question': 'نوع السؤال', 'Right, run 1': 'صحيح، تشغيل 1', 'Right, run 2': 'صحيح، تشغيل 2',
    'Not right in one or both': 'غير صحيح في أحدهما أو كليهما', 'Answer given to the judge': 'الإجابة المعروضة على الـ judge', 'Number': 'العدد', 'Marked correct': 'حكم: صحيحة',
    'Marked incomplete': 'حكم: ناقصة', 'Marked wrong': 'حكم: خطأ', 'Mark as it should be': 'الحكم كما يجب', 'Message': 'الرسالة', 'Sent the right way': 'ذهبت للطريق الصحيح',
    'Decided by code alone': 'قررها الكود وحده',
    # summary
    'Reading scans': 'قراءة الصفحات الممسوحة', 'numbers read right by the local 4B model alone, before the corrections': 'أرقام قرأها الموديل المحلي 4B وحده صحيحة، قبل التصحيح',
    'Search': 'البحث', 'a needed source is in the first 5': 'مصدر مطلوب في أول 5 نتائج', 'Search, links and rewriting': 'البحث والروابط وإعادة الصياغة',
    'needed sources that reach the model (context recall)': 'المصادر المطلوبة التي تصل للموديل (context recall)', 'Answers': 'الإجابات',
    'right as a whole, marked by a stronger model, two runs': 'صحيحة بالكامل، بتصحيح موديل أقوى، في تشغيلين', 'wrong (the others are incomplete)': 'خطأ (والباقي ناقصة)',
    'claims that the cited sources support (faithfulness)': 'معلومات تدعمها المصادر المذكورة (faithfulness)', 'Refusals': 'الرفض', 'refused when it must': 'رفض ما يجب رفضه',
    'Time': 'الوقت', 'answer step, half of the questions / 95% of them': 'خطوة الإجابة، لنصف الأسئلة ثم لـ 95% منها', 'Cost': 'التكلفة',
    'model cost of 1,000 questions, answer step': 'تكلفة الموديل لكل 1,000 سؤال، خطوة الإجابة',
    # rows
    'Nuqta OCR 0.8B (local)': 'Nuqta OCR 0.8B (محلي)', 'Nuqta OCR 4B (local)': 'Nuqta OCR 4B (محلي)', 'Gemini 3.8 Flash, batch, low thinking': 'Gemini 3.8 Flash، batch، تفكير low',
    'Gemini 3.8 Flash, batch': 'Gemini 3.8 Flash، batch', 'gemini-low and nuqta-0.8b': 'gemini-low وnuqta-0.8b', 'nuqta-0.8b and nuqta-4b': 'nuqta-0.8b وnuqta-4b',
    'one article, one chunk (ours)': 'مادة واحدة في كل chunk (طريقتنا)', 'yes': 'نعم', 'no': 'لا',
    'Search and reranker, first 5': 'البحث والـ reranker، أول 5', '+ linked sources': '+ المصادر المرتبطة', '+ rewriting': '+ إعادة الصياغة',
    '+ parts of a service together': '+ أجزاء الخدمة معا', 'Live version': 'النسخة الحالية',
    'First version: the model copies its quotes': 'أول نسخة: الموديل ينسخ النص بنفسه', 'The model gives sentence numbers, code fetches the quote': 'الموديل يكتب رقم الجملة، والكود يحضر النص',
    'Run 2, with 3 rejected questions asked again after a fix': 'تشغيل 2، مع إعادة 3 أسئلة مرفوضة بعد إصلاح',
    'Everyday and follow-up questions are rewritten for the search': 'إعادة صياغة أسئلة العامية والمتابعة للبحث', 'Run 4, with 2 questions asked again after a fix': 'تشغيل 4، مع إعادة سؤالين بعد إصلاح',
    'Units and language are checked by code': 'الكود يراجع الوحدات واللغة', 'Units are asked for in the language of the answer': 'طلب الوحدات بلغة الإجابة', 'High thinking': 'تفكير high',
    'Run 8, with 5 questions asked again: all parts of a service come together': 'تشغيل 8، مع إعادة 5 أسئلة: أجزاء الخدمة تأتي معا', 'Formal Arabic, dates, suggestions (live)': 'الفصحى والتواريخ والأسئلة المقترحة (الحالية)',
    'First version (run 1)': 'أول نسخة (تشغيل 1)', 'With high thinking (run 9)': 'بتفكير high (تشغيل 9)', 'Live rules, paid key, run 1': 'القواعد الحالية، key مدفوع، تشغيل 1',
    'Live rules, paid key, run 2': 'القواعد الحالية، key مدفوع، تشغيل 2', '**3.5 Flash-Lite, high (in use)**, run 1': '**3.5 Flash-Lite، high (المستخدم)**، تشغيل 1',
    '**3.5 Flash-Lite, high (in use)**, run 2': '**3.5 Flash-Lite، high (المستخدم)**، تشغيل 2', '3.5 Flash-Lite, low': '3.5 Flash-Lite، low', '3.1 Flash-Lite, low': '3.1 Flash-Lite، low',
    '3.8 Flash, low': '3.8 Flash، low', 'Direct': 'مباشر', 'Everyday Arabic': 'عامية', 'Dates and versions': 'تواريخ ونسخ', 'Sources that disagree': 'مصادر متعارضة',
    'Foreign investors': 'مستثمر أجنبي', 'A user tells their case': 'مستخدم يحكي حالته', 'Follow-up': 'متابعة', 'Must be refused': 'يجب رفضه',
    'The confirmed answer in other words': 'الإجابة المؤكدة بكلمات أخرى', 'The same with one fact changed': 'نفسها مع تغيير معلومة واحدة',
    'Greeting, thanks or another subject': 'تحية أو شكر أو موضوع آخر', 'Short tax question': 'سؤال ضرائب قصير',
}
# These are names, so they stay as they are.
KEEP = re.compile(r'CER|WER|Number (?:recall|precision|F1)|(?:Hit|Recall|Precision|nDCG)@\d+|MRR|Context (?:recall|precision)|Faithfulness|Gemini 3\.8 Flash|Tesseract|(?:BM25|e5-small|bge-m3|hybrid)\b.*|(?:[a-z]\d\d ?)+')


# In a line that runs from the right, "7 / 13" shows as "13 / 7" and "3.5 Flash" as "Flash 3.5". An invisible left-to-right mark on both sides keeps them in order.
MARK = '\u200e'
IN_ORDER = re.compile(r'P50 / P95|\d+ / \d+|[+-]\d[\d.]*%?|\d{4}-\d\d-\d\d|\d\.\d Flash(?:-Lite)?')


def keep_order(text):
    return IN_ORDER.sub(lambda x: MARK + x[0] + MARK, text.replace(MARK, ''))


def cell(text):
    return keep_order(translate(text))


def translate(text):
    if text in WORDS:
        return WORDS[text]
    text = re.sub(r'^(\d+) words, (\d+) shared$', r'\1 كلمة، \2 مشتركة', text)
    text = re.sub(r'^(\d+) / (\d+) seconds$', r'\1 ثم \2 ثانية', text)
    text = re.sub(r'(?<=\d) and (?=\d)', ' و', re.sub(r'(?<=\d) of (?=\d)', ' من ', re.sub(r'(?<=\d) to (?=[-+\d])', ' إلى ', text)))
    if re.search('[A-Za-z]', text) and not KEEP.fullmatch(text):
        raise ValueError(f'no Arabic for: {text}')
    return text


def table(english):
    lines = english.split('\n')
    if 'better / worse' in lines[0]:  # this head is in Arabic, so its two numbers must run from the right too
        lines = [re.sub(r'\| (\d+) / (\d+) \|', r'| \1 and \2 |', l) for l in lines]
    return '\n'.join(l if i == 1 else '| ' + ' | '.join(cell(c) for c in l[2:-2].split(' | ')) + ' |' for i, l in enumerate(lines))
