from voiceflow.lexicon import Lexicon, Rule


def test_first_edit_can_be_undone_and_disabled_book_stays_inactive(tmp_path):
    path = tmp_path / 'lexicon.json'
    book = Lexicon([Rule('酷达', 'CUDA')], enabled=False, contextual=True)
    book.save(path)
    assert Lexicon.previous(path).rules == ()
    assert Lexicon.read(path).correct('酷达') == '酷达'
    assert Lexicon.read(path).hints == ()


def test_controller_preserves_original_and_uses_weighted_opt_in_terms(tmp_path):
    from threading import Thread
    from types import SimpleNamespace
    from voiceflow.config import Config
    from voiceflow.controller import Controller

    class Engine:
        def decode(self, pcm, hints=()):
            calls.append(hints)
            return '酷达和voiceflow'

    rules = [Rule('酷达', 'CUDA'), Rule('', 'VoiceFlow', weight=90), Rule('', '忽略', enabled=False)]
    calls = []
    app = Controller(tmp_path, tmp_path/'config.json', Config())
    app.model = SimpleNamespace(kind='qwen3-asr')
    app.engine = Engine()
    Thread(target=app.recognize, daemon=True).start()
    for contextual in (False, True):
        app.lexicon = Lexicon(rules, contextual=contextual)
        app.submit(b'audio')
        entry, _ = app.output.get(timeout=2)
        assert entry['text'] == 'CUDA和VoiceFlow'
        assert entry['original'] == '酷达和voiceflow'
        app.output.task_done()
    assert calls == [(), ('VoiceFlow', 'CUDA')]


def test_review_suggestions_count_distinct_sentences_and_forget_cleared_text():
    book = Lexicon([Rule('酷达', 'CUDA')])
    lines = ['我要用千问三和GPU。酷达', '千问三和GPU很好用，酷达', '测试千问三，GPU。', '一次一次一次']
    suggestions = dict(book.suggest(lines))
    assert suggestions['千问三'] == 3 and suggestions['GPU'] == 3
    assert '酷达' not in suggestions and '一次' not in suggestions
    assert book.correct('千问三和GPU') == '千问三和GPU'
    assert book.suggest([]) == []


def test_corrections_match_longest_literal_and_do_not_cascade():
    book = Lexicon([Rule('酷达', 'CUDA'), Rule('酷达核心', 'CUDA Core'),
                    Rule('CUDA', '显卡'), Rule('c加加', 'C++'), Rule('16', '十六'),
                    Rule('', 'VoiceFlow'), Rule('禁止', '禁用', enabled=False)])
    assert book.correct('酷达核心用酷达，c加加和voiceflow') == 'CUDA Core用CUDA，C++和VoiceFlow'
    assert book.correct('CUDA CUDAx 16 116 FP16 禁止') == '显卡 CUDAx 十六 116 FP16 禁止'
    assert Lexicon().correct('原文') == '原文'


def test_import_is_staged_validated_and_reversible(tmp_path):
    import pytest
    path = tmp_path / 'lexicon.json'
    original = Lexicon([Rule('酷达', 'CUDA')])
    original.save(path)
    source = tmp_path / '行业.csv'
    source.write_text('错词,正词,分类,权重,启用\n,VoiceFlow,软件,90,是\n千问三,Qwen3,模型,80,否\n', encoding='utf-8-sig')
    draft = original.merge(source)
    assert draft.correct('voiceflow 千问三') == 'VoiceFlow 千问三'
    assert Lexicon.read(path).rules == original.rules
    draft.save(path)
    assert Lexicon.read(path).rules == draft.rules
    assert Lexicon.previous(path).rules == original.rules
    source.write_text('错词,正词\n酷达,别的\n', encoding='utf-8')
    with pytest.raises(ValueError):
        draft.merge(source)
    assert Lexicon.read(path).rules == draft.rules
    words = tmp_path / '词表.txt'
    words.write_text('人工智能 88\nVisual Studio\n# comment\n人工智能 88\n', encoding='utf-8')
    terms = Lexicon().merge(words).rules
    assert [(t.target, t.weight) for t in terms] == [('人工智能', 88), ('Visual Studio', 50)]
