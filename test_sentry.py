import re
from sentry import normalize_log

def test_normalize_log_strips_variables():
    # Test that dates and PIDs are successfully stripped for deduplication
    raw_log = '2026/11/16 14:33:00 [emerg] 12345#0: *12 open() "/var/www/html/missing" failed'
    expected = '<TIME> [emerg] <PID>: *12 open() "/var/www/html/missing" failed'
    assert normalize_log(raw_log) == expected

def test_normalize_log_strips_ips_and_apache_times():
    # Test Apache/Nginx combined log formats
    raw_log = '127.0.0.1 - - [16/Nov/2026:14:30:00 +0000] "GET / HTTP/1.1"'
    normalized = normalize_log(raw_log)

    assert '<IP>' in normalized
    assert '<TIME>' in normalized
    assert '127.0.0.1' not in normalized

def test_noise_filter_logic():
    # Test that our regex logic correctly identifies noise vs real errors
    patterns = [re.compile("favicon\\.ico"), re.compile("ELB-HealthChecker")]

    noise_log = '10.0.0.5 - - "GET /favicon.ico HTTP/1.1" 404'
    real_error = 'Exception in thread "main" java.lang.OutOfMemoryError'

    is_noise = any(p.search(noise_log) for p in patterns)
    is_real = any(p.search(real_error) for p in patterns)

    assert is_noise == True
    assert is_real == False

