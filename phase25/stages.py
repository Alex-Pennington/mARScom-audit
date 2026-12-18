STAGES = 'dispatch view arrival message extras finish mutex open_db schema purge receipts index_check prepare step cleanup'.split()
WRAPS = ['pthread_mutex_lock','sqlite3_open','sqlite3_exec','sqlite3_prepare_v2',
         'sqlite3_step','sqlite3_finalize','sqlite3_close']
FLAGS = ['-Wl,--wrap='+fn for fn in WRAPS]
