from understudy.pixels import invert_pixel


def test_inverts_black_to_white():
    assert invert_pixel(0) == 255
    
def test_inverts_white_to_black():
    assert invert_pixel(255) == 0
    
def test_inverts_dark_gray():
    assert invert_pixel(64) == 191
    
def test_inverts_medium_gray():
    assert invert_pixel(128) == 127
    
def test_inverting_twice_returns_original_pixel():
    assert invert_pixel(invert_pixel(42)) == 42