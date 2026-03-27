#!/usr/bin/env python3
"""
Test the URL filtering to ensure business URLs are properly validated.
This verifies that directory pages, blogs, and listing sites are excluded.
"""

from lead_finder import _is_business_url

# Test cases
test_cases = [
    # Real business websites (should PASS)
    ("https://www.juegostudio.com", True, "Target company - should pass"),
    ("https://www.techstartup.io", True, "Real tech company"),
    ("https://www.lawfirm.com", True, "Real law firm"),
    ("https://www.restaurant.net", True, "Real restaurant"),
    ("https://acme-consulting.com", True, "Real consulting firm"),
    
    # Bad URLs - Directories/Listings (should FAIL)
    ("https://www.foodindustry.com/articles/the-top-50-fast-food-chains-in-the-u-s-2024/", False, "Article/blog post"),
    ("https://www.yelp.com/search?find_desc=Quick+Service+Restaurants", False, "Yelp review site"),
    ("https://www.tripadvisor.com/Restaurants-g60805", False, "TripAdvisor listing"),
    ("https://www.opentable.com/metro/jacksonville-restaurants", False, "OpenTable listing"),
    ("https://restaurantbusinessonline.com/top-500-chains", False, "News/ranking site"),
    ("https://en.wikipedia.org/wiki/List_of_restaurants", False, "Wikipedia directory"),
    ("https://www.nrn.com/top-500-restaurants/", False, "Restaurant news/ranking"),
    ("https://guide.michelin.com/us/en/restaurants", False, "Directory guide"),
    ("https://www.reddit.com/r/restaurants/", False, "Reddit discussion"),
    ("https://blog.example.com/restaurants", False, "Blog URL"),
    ("https://example.com/blog/best-restaurants", False, "Blog path"),
    ("https://directory-of-restaurants.com", False, "Directory domain"),
]

print("Testing URL Filtering")
print("=" * 80)

passed = 0
failed = 0

for url, expected, description in test_cases:
    result = _is_business_url(url)
    status = "✓ PASS" if result == expected else "✗ FAIL"
    
    if result == expected:
        passed += 1
    else:
        failed += 1
    
    print(f"{status} | {description}")
    print(f"       URL: {url}")
    print(f"       Expected: {expected}, Got: {result}")
    print()

print("=" * 80)
print(f"Results: {passed} passed, {failed} failed out of {len(test_cases)} tests")

if failed == 0:
    print("✓ All tests passed! URL filtering is working correctly.")
else:
    print(f"✗ {failed} test(s) failed. Review the filtering logic.")
