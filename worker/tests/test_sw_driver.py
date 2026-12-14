from worker.sw_driver import outcome


def test_outcome_reads_the_helper_status():
    assert outcome("chunk_01: done, 5 copies, V2 human % 95 90") == "done"
    assert outcome("chunk_01: stopped at copy 3: site says: Daily limit reached") == "stopped"
    assert outcome("chunk_01 copy 2: scanning") == "running"
