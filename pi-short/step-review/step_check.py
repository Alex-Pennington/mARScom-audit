"""Independent validation of a known-bad step history against the modem table.

This supplements the workload checker. It cannot replace validation of the
attempt, its process exit, receiver state, provenance, timing and memory.
"""
from decimal import Decimal
from math import isfinite


def require(value, reason):
    if not value:
        raise ValueError(reason)


def number(value):
    return type(value) in (int, float) and isfinite(value)


def check_steps(record, row):
    require(record['row_id']==row['id'], 'wrong row')
    pc=record['precheck']
    require(pc['kind']=='known-bad' and pc['satisfied'] is True and
            record['result']=='fail','expected a failed decode')
    snr=row['snr_db']
    require(number(pc['snr_row_db']) and pc['snr_row_db']==snr,'wrong table SNR')
    steps=pc['steps']
    require(type(steps) is list and 1<=len(steps)<=3,'bad step count')
    sync=row['kind']=='sync'
    initial=-10 if sync or snr>=40 else snr-10
    bits=record['bits_sent']
    require(type(bits) is int and bits>0,'bad bit count')
    limit=None if sync else int(Decimal(str(row['max_ber']))*bits)
    for i,step in enumerate(steps):
        expected=initial-10*i
        require(number(step['snr_db']) and step['snr_db']==expected and
                number(step['offset_db']) and step['offset_db']==snr-expected,'step order')
        n=step['bit_errors']
        require(type(n) is int and 0<=n<=bits,'bad error count')
        if i+1<len(steps):
            require(step['result']=='pass' and (sync or n<=limit),'prior failure')
        else:
            require(step['result']=='fail' and n==record['bit_errors'],'terminal result')
            require(number(pc['snr_used_db']) and pc['snr_used_db']==expected and
                    number(pc['offset_db']) and pc['offset_db']==snr-expected and
                    record['channel']['snr_db']==expected,'terminal SNR')
    return len(steps)
