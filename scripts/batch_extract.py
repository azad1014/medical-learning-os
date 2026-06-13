import sys, os, time, json

print('[batch_extract] Starting...', flush=True)

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)
os.chdir(project_root)

print('[batch_extract] Loading modules...', flush=True)
try:
    from src.database.connection import get_engine, init_db, get_session
    from src.database.models import Disease, ChunkDisease, Chunk
    from src.extraction.disease_extractor import DiseaseExtractionService
    from src.llm.deepseek import DeepSeekProvider
    from src.llm.service import LLMService
    from src.config.settings import settings
    print('[batch_extract] Modules loaded OK', flush=True)
except Exception as e:
    print('[FATAL] Import failed:', e, flush=True)
    sys.exit(1)

def main():
    print('[batch_extract] Connecting DB...', flush=True)
    engine = get_engine()
    init_db(engine)
    session = get_session(engine)

    total_dz = session.query(Disease).count()
    chunks_w_dz = session.query(Chunk).filter(Chunk.disease.isnot(None), Chunk.disease != '').count()
    total_assoc = session.query(ChunkDisease).count()
    with_def = session.query(Disease).filter(Disease.definition.isnot(None), Disease.definition != '', Disease.definition != 'None').count()
    api_ok = bool(settings.deepseek_api_key)

    print()
    print('Diseases:', total_dz)
    print('Chunks w/ dz:', chunks_w_dz)
    print('Associations:', total_assoc)
    print('With definition:', with_def)
    print('API Key set:', api_ok)
    print()

    args = set(sys.argv[1:])
    if '--info' in args:
        print('[batch_extract] --info mode done')
        session.close()
        return

    if not api_ok:
        print('[batch_extract] ERROR: No API key. Set DEEPSEEK_API_KEY in .env')
        session.close()
        return

    test_mode = '--test' in args
    test_count = 3
    if test_mode:
        idx = sys.argv.index('--test')
        if idx + 1 < len(sys.argv):
            try: test_count = int(sys.argv[idx + 1])
            except: pass

    diseases = session.query(Disease).filter(
        (Disease.definition.is_(None)) | (Disease.definition == '') | (Disease.definition == 'None')
    ).order_by(Disease.id).all()

    if test_mode:
        diseases = diseases[:test_count]
        print('[batch_extract] TEST mode:', len(diseases), 'diseases')

    if not diseases:
        print('[batch_extract] No diseases need extraction')
        session.close()
        return

    print('[batch_extract] Extracting', len(diseases), 'diseases...')

    llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
    service = DiseaseExtractionService(llm_service=llm)

    ok = fail = skip = 0
    for i, d in enumerate(diseases):
        sys.stdout.write('  [' + str(i+1) + '/' + str(len(diseases)) + '] ' + d.name[:30] + '... ')
        sys.stdout.flush()
        try:
            links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).all()
            chunk_texts = []
            if links:
                chunk_ids = [l.chunk_id for l in links]
                chunks = session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
                chunk_texts = [c.text_content for c in chunks if c.text_content]
            if not chunk_texts:
                chunks = session.query(Chunk).filter(Chunk.text_content.contains(d.name)).limit(10).all()
                chunk_texts = [c.text_content for c in chunks if c.text_content]
            if not chunk_texts:
                print('NO CHUNKS')
                skip += 1
                continue
            result = service.extract_disease(d.name, chunk_texts[:30], session)
            if result.success:
                print('OK [' + str(len(result.fields_extracted)) + ']')
                ok += 1
            else:
                print('FAIL:', result.error_message[:40])
                fail += 1
        except Exception as e:
            print('ERROR:', str(e)[:40])
            fail += 1
        time.sleep(0.3)

    print()
    print('DONE. OK=' + str(ok) + '  FAIL=' + str(fail) + '  SKIP=' + str(skip))
    session.close()

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
    print('[batch_extract] Done')