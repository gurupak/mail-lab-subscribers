import asyncio
import json
import os
import subprocess
from datetime import date
from pathlib import Path

import httpx

import maillab
import maillab.commands

path ="data/subscribers.csv"


def run_maillab(words: list[str]) -> subprocess.CompletedProcess[str]:
    # Runs "uv run maillab ..." like you do in the terminal, and keeps what it printed.
    return subprocess.run(["uv", "run", "maillab"] + words, capture_output=True, text=True)


def test_total_counts_every_subscriber() -> None:
    good = maillab.read_subscribers(path, date.fromisoformat("2026-11-20")).subscribers
    assert maillab.count_total(good) == 24


def test_each_group_has_eight_subscribers() -> None:
    good = maillab.read_subscribers(path, date.fromisoformat("2026-11-20")).subscribers
    groups = maillab.count_groups(good)
    assert groups.get("tea-curious", 0) == 8
    assert groups.get("gift-buyers", 0) == 8
    assert groups.get("daily-drinkers", 0) == 8


def test_last_30_days_includes_the_30th_day_back() -> None:
    # 7 includes 2026-10-21 (exactly 30 days back) and leaves out 2026-10-20.
    run_date = date.fromisoformat("2026-11-20")
    good = maillab.read_subscribers(path, run_date).subscribers
    assert maillab.count_since(good, run_date, 30) == 7


def test_next_send_is_first_monday_of_next_month() -> None:
    run_date = date.fromisoformat("2026-11-20")
    assert maillab.next_send(run_date) == date.fromisoformat("2026-12-07")


def test_next_send_in_december_moves_into_next_year() -> None:
    run_date = date.fromisoformat("2026-12-07")
    assert maillab.next_send(run_date) == date.fromisoformat("2027-01-04")


def test_short_subject_has_no_problems() -> None:
    text = "Subject: The Steep Club opens Monday\nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == []


def test_subject_of_50_characters_has_no_problems() -> None:
    text = "Subject: Your Steep Club box ships on Monday with new teas.\nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == []


def test_subject_of_51_characters_is_too_long() -> None:
    text = "Subject: Your Steep Club box ships on Monday with fresh teas\nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == ["subject is too long"]


def test_empty_subject_is_empty() -> None:
    text = "Subject:\nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == ["subject is empty"]


def test_subject_of_only_spaces_is_empty() -> None:
    text = "Subject:     \nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == ["subject is empty"]


def test_no_subject_line_is_missing() -> None:
    text = "Preview: Your monthly tea box.\n\nHi {{first_name}},\n"
    assert maillab.check_subject(maillab.Issue(text)) == ["subject is missing"]


def test_issue_01_has_no_problems() -> None:
    issue = maillab.read_issue("issues/issue-01.md")
    assert maillab.check_issue(issue) == []


def test_preview_of_91_characters_is_too_long() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free, too.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["preview is too long"]


def test_preview_same_as_subject_repeats_the_subject() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: PROCARMA Club opens Monday\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["preview repeats the subject"]


def test_preview_same_as_subject_in_other_case_repeats_the_subject() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: procarma club opens monday\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["preview repeats the subject"]


def test_greeting_without_first_name_is_a_problem() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.\n"
        + "\n"
        + "Hi there,\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["greeting has no {{first_name}}"]


def test_http_link_is_not_https() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](http://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["link is not https"]


def test_two_links_one_http_are_two_problems() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "[See this month's teas](http://procarma.example/teas)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link", "link is not https"]


def test_two_http_links_are_three_problems() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](http://procarma.example/procarma-club)\n"
        + "\n"
        + "[See this month's teas](http://procarma.example/teas)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link", "link is not https", "link is not https"]


def test_second_link_with_the_same_url_is_allowed() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [Pick your teas](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == []


def test_two_https_links_with_different_urls_are_more_than_one_link() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [See this month's teas](https://procarma.example/teas)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link"]


def test_three_links_with_the_same_url_are_more_than_one_link() -> None:
    # Two links with the same URL is the limit; a third one goes past it.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [Pick your teas](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Still deciding? [Read about the box](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link"]


def test_two_http_links_with_the_same_url_are_two_problems() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](http://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [Pick your teas](http://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["link is not https", "link is not https"]


def test_guaranteed_in_the_body_is_a_problem() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "Guaranteed results with every box.\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ['uses "guaranteed"']


def test_banned_word_in_capitals_in_the_subject_is_a_problem() -> None:
    text = (
        "Subject: GUARANTEED tea every Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ['uses "guaranteed"']


def test_risk_free_in_the_preview_is_a_problem() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Try your first month risk-free.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ['uses "risk-free"']


def test_100_percent_in_the_body_is_a_problem() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "Loved by 100% of stores.\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ['uses "100%"']


def test_each_banned_word_is_one_problem() -> None:
    # "guaranteed" is used twice but reported once.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "Guaranteed flavour, guaranteed freshness, 100% risk-free.\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ['uses "guaranteed"', 'uses "risk-free"', 'uses "100%"']


def test_banned_word_only_in_the_footer_is_not_a_problem() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you asked for 100% of our news.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == []


def test_banned_word_at_the_end_of_an_issue_without_a_footer_is_a_problem() -> None:
    # With no footer to skip, the last two lines are body text and are checked.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team, 100% tea people\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["footer is missing", 'uses "100%"']


def test_link_in_the_unsubscribe_line_does_not_count() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](https://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == []


def test_link_in_the_reason_line_does_not_count() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA [waitlist](https://procarma.example/waitlist)\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == []


def test_link_only_in_the_footer_is_link_missing() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](https://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["link is missing"]


def test_same_url_second_link_and_a_footer_link_are_allowed() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [Pick your teas](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](https://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == []


def test_different_second_link_is_still_too_many_with_a_footer_link() -> None:
    # Guards the limit: leaving the footer link out must not let a second body URL through.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Ready to start now? [See this month's teas](https://procarma.example/teas)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](https://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link"]


def test_link_on_the_sign_off_line_counts() -> None:
    # Guards the edge: the line just above the footer is body text, so its link counts.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team · [Our story](https://procarma.example/story)\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link"]


def test_link_in_a_broken_footer_counts() -> None:
    # The reason line is wrong, so there is no footer: its last two lines are body text and their links count.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You joined the waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](https://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link", "footer is missing"]


def test_http_link_in_the_footer_is_not_https() -> None:
    # A footer link doesn't count toward the number of links, but it must still be https.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · [Manage](http://procarma.example/prefs) · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["link is not https"]


def test_link_above_the_greeting_counts() -> None:
    # Guards the edge: only footer links are left out. A link above the greeting is a second URL.
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders.\n"
        + "\n"
        + "[View in browser](https://procarma.example/web)\n"
        + "\n"
        + "Hi {{first_name}},\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
        + "\n"
        + "You're getting this because you joined the PROCARMA waitlist.\n"
        + "PROCARMA, {{company_address}} · Unsubscribe: {{unsubscribe_url}}\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["more than one link"]


def test_no_greeting_and_no_footer_are_two_problems() -> None:
    text = (
        "Subject: PROCARMA Club opens Monday\n"
        + "Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.\n"
        + "\n"
        + "[Join PROCARMA Club](https://procarma.example/procarma-club)\n"
        + "\n"
        + "Steep well,\n"
        + "The PROCARMA team\n"
    )
    assert maillab.check_issue(maillab.Issue(text)) == ["greeting has no {{first_name}}", "footer is missing"]


def test_subject_length_is_what_len_counts() -> None:
    # Looks like 50 characters, but 👍🏽 is two pieces (thumbs up + skin tone), so len() counts 51.
    text = "Subject: 👍🏽 Thanks for joining PROCARMA Club. See you Monday\nPreview: Your monthly tea box.\n"
    assert maillab.check_subject(maillab.Issue(text)) == ["subject is too long"]


def test_issue_01_has_one_link() -> None:
    issue = maillab.read_issue("issues/issue-01.md")
    assert issue.links == ["https://procarma.example/procarma-club"]


def test_personalize_puts_first_name_in_place() -> None:
    text = maillab.read_issue("issues/issue-01.md").personalize("Ayesha")
    assert "Hi Ayesha," in text
    assert "{{first_name}}" not in text


def test_personalize_leaves_unsubscribe_url() -> None:
    text = maillab.read_issue("issues/issue-01.md").personalize("Ayesha")
    assert "Unsubscribe: {{unsubscribe_url}}" in text


def test_full_name_is_first_then_last() -> None:
    ayesha = maillab.read_subscribers(path, date.fromisoformat("2026-11-20")).subscribers[0]
    assert ayesha.full_name() == "Ayesha Khan"


def test_import_accepts_maria_ines() -> None:
    accepted: list[str] = []
    for result in maillab.import_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20")):
        if result.subscriber is not None:
            accepted.append(result.first_name)
    assert accepted == ["Maria", "Ines"]


def test_import_rejects_omar_lena_kofi_hana_sara_tom() -> None:
    rejected: list[str] = []
    for result in maillab.import_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20")):
        if result.subscriber is None:
            rejected.append(result.first_name)
    assert rejected == ["Omar", "Lena", "Kofi", "Hana", "Sara", "Tom"]


def test_mixed_case_email_is_accepted_in_lowercase() -> None:
    # data/mixed-case-signups.csv has Maria's email as Maria.Lopez@EXAMPLE.COM
    subscriber = maillab.import_subscribers("data/mixed-case-signups.csv", date.fromisoformat("2026-11-20"))[0].subscriber
    assert subscriber is not None
    assert subscriber.email == "maria.lopez@example.com"


def test_email_not_at_example_com_is_rejected() -> None:
    reasons: dict[str, str] = {}
    for result in maillab.import_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20")):
        reasons[result.first_name] = result.reason
    assert reasons["Sara"] == "email - must be at @example.com"


def test_joined_after_the_run_date_is_rejected() -> None:
    reasons: dict[str, str] = {}
    for result in maillab.import_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20")):
        reasons[result.first_name] = result.reason
    assert reasons["Tom"] == "joined_on - is after the run date"


def test_joined_on_the_run_date_is_accepted() -> None:
    row = {
        "first_name": "Maria",
        "last_name": "Lopez",
        "email": "maria.lopez@example.com",
        "group": "tea-curious",
        "joined_on": "2026-11-20",
        "consent": "waitlist form",
    }
    subscriber = maillab.Subscriber.model_validate(row)
    assert maillab.check_subscriber(subscriber, date.fromisoformat("2026-11-20")) == []


def test_new_signups_gives_2_good_subscribers() -> None:
    report = maillab.read_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20"))
    assert len(report.subscribers) == 2


def test_new_signups_gives_6_problems() -> None:
    report = maillab.read_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20"))
    assert len(report.problems) == 6


def test_problem_has_its_row_and_field() -> None:
    # Omar's empty email is on line 3 of the file (the header is line 1).
    report = maillab.read_subscribers("data/new-signups.csv", date.fromisoformat("2026-11-20"))
    assert report.problems[0].row == 3
    assert report.problems[0].field == "email"


def test_import_with_no_file_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["import", "data/no-such-file.csv"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_import_with_wrong_columns_stops_with_one_sentence_and_exit_2() -> None:
    # data/wrong-columns.csv starts with "name,email"
    result = run_maillab(["import", "data/wrong-columns.csv"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_import_with_problems_prints_every_row_and_exits_1() -> None:
    result = run_maillab(["import", "data/new-signups.csv", "--run-date", "2026-11-20"])
    assert result.returncode == 1
    assert len(result.stdout.splitlines()) == 8


def test_import_of_a_clean_file_exits_0() -> None:
    result = run_maillab(["import", "data/mixed-case-signups.csv", "--run-date", "2026-11-20"])
    assert result.returncode == 0


def test_impossible_run_date_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["next-send", "--run-date", "2026-02-30"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_since_days_that_is_not_a_number_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["subscribers", "--since-days", "abc"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_flag_without_a_value_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["next-send", "--run-date"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_folder_instead_of_a_file_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["import", "data"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_strict_import_stops_at_the_first_problem() -> None:
    result = run_maillab(["import", "data/new-signups.csv", "--run-date", "2026-11-20", "--strict"])
    lines = result.stdout.splitlines()
    assert result.returncode == 1
    assert len(lines) == 2
    assert lines[0].startswith("row 2, Maria: accepted")
    assert lines[1].startswith("row 3, Omar: rejected")


def test_strict_import_of_a_clean_file_exits_0() -> None:
    result = run_maillab(["import", "data/mixed-case-signups.csv", "--run-date", "2026-11-20", "--strict"])
    assert result.returncode == 0
    assert len(result.stdout.splitlines()) == 1


def test_strict_before_the_file_works_the_same() -> None:
    result = run_maillab(["import", "--strict", "data/new-signups.csv", "--run-date", "2026-11-20"])
    lines = result.stdout.splitlines()
    assert result.returncode == 1
    assert len(lines) == 2
    assert lines[0].startswith("row 2, Maria: accepted")
    assert lines[1].startswith("row 3, Omar: rejected")


def test_run_date_before_the_file_works_the_same() -> None:
    result = run_maillab(["import", "--run-date", "2026-11-20", "data/new-signups.csv"])
    assert result.returncode == 1
    assert len(result.stdout.splitlines()) == 8


def test_unknown_flag_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["import", "data/new-signups.csv", "--strcit"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_unreadable_file_stops_with_one_sentence_and_exit_2(tmp_path: Path) -> None:
    locked = tmp_path / "locked.csv"
    locked.write_text(Path("data/new-signups.csv").read_text())
    locked.chmod(0o000)  # no one may read it
    result = run_maillab(["import", str(locked)])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_binary_file_stops_with_one_sentence_and_exit_2() -> None:
    # data/binary.csv holds bytes that are not text
    result = run_maillab(["import", "data/binary.csv"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def run_send_in(folder: Path, issue_text: str, words: list[str]) -> subprocess.CompletedProcess[str]:
    # Runs "maillab send issue.md ..." inside folder, with a copy of the subscribers,
    # so the plan is written to folder/outbox/plan.json and never into the project.
    (folder / "data").mkdir()
    (folder / "data" / "subscribers.csv").write_text(Path("data/subscribers.csv").read_text())
    (folder / "issue.md").write_text(issue_text)
    project = str(Path.cwd())
    return subprocess.run(
        ["uv", "run", "--project", project, "maillab", "send", "issue.md"] + words,
        cwd=folder,
        capture_output=True,
        text=True,
    )


def test_send_dry_run_plans_one_entry_per_subscriber(tmp_path: Path) -> None:
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    plan = json.loads((tmp_path / "outbox" / "plan.json").read_text())
    assert len(plan["entries"]) == 24


def test_send_dry_run_first_entry_is_to_ayesha(tmp_path: Path) -> None:
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    first = json.loads((tmp_path / "outbox" / "plan.json").read_text())["entries"][0]
    assert first["to"] == "ayesha.khan@example.com"
    assert "Hi Ayesha" in first["text"]


def test_send_with_a_failing_issue_writes_no_plan(tmp_path: Path) -> None:
    failing = Path("issues/issue-01.md").read_text().replace("Hi {{first_name}},", "Hi there,")
    result = run_send_in(tmp_path, failing, ["--dry-run", "--run-date", "2026-12-07"])
    assert result.returncode == 1
    assert not (tmp_path / "outbox" / "plan.json").exists()


def test_send_dry_run_fills_every_placeholder(tmp_path: Path) -> None:
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    plan = json.loads((tmp_path / "outbox" / "plan.json").read_text())
    for entry in plan["entries"]:
        assert "{{" not in entry["subject"]
        assert "{{" not in entry["text"]
    first = plan["entries"][0]["text"]
    assert "12 Leaf Lane, Portland, OR 97201" in first
    assert "https://procarma.example/unsubscribe" in first


def test_send_dry_run_plan_holds_the_run_date(tmp_path: Path) -> None:
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    plan = json.loads((tmp_path / "outbox" / "plan.json").read_text())
    assert plan["run_date"] == "2026-12-07"


def test_send_without_dry_run_stops_with_exit_2(tmp_path: Path) -> None:
    result = run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--run-date", "2026-12-07"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr
    assert not (tmp_path / "outbox" / "plan.json").exists()


def test_unknown_command_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab(["sned", "issues/issue-01.md"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_no_command_stops_with_one_sentence_and_exit_2() -> None:
    result = run_maillab([])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def run_maillab_in(folder: Path, words: list[str]) -> subprocess.CompletedProcess[str]:
    # Runs "maillab ..." inside folder, like run_send_in, without copying anything.
    project = str(Path.cwd())
    return subprocess.run(["uv", "run", "--project", project, "maillab"] + words, cwd=folder, capture_output=True, text=True)


def write_plan_with_subject(folder: Path, subject: str) -> None:
    # Builds a real plan in folder, then changes entry 1's subject, as if edited by hand.
    run_send_in(folder, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    plan_file = folder / "outbox" / "plan.json"
    plan = json.loads(plan_file.read_text())
    plan["entries"][0]["subject"] = subject
    plan_file.write_text(json.dumps(plan, indent=2))


def test_from_plan_catches_a_60_character_subject(tmp_path: Path) -> None:
    write_plan_with_subject(tmp_path, "PROCARMA Club opens Monday: your first box of teas is on us!")  # 60
    result = run_maillab_in(tmp_path, ["send", "--from-plan", "--dry-run"])
    lines = result.stdout.splitlines()
    assert result.returncode == 1
    assert len(lines) == 1
    assert lines[0].startswith("entry 1, subject")


def test_from_plan_passes_an_untouched_plan(tmp_path: Path) -> None:
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07"])
    result = run_maillab_in(tmp_path, ["send", "--from-plan", "--dry-run"])
    assert result.returncode == 0


def test_from_plan_passes_a_50_character_subject(tmp_path: Path) -> None:
    write_plan_with_subject(tmp_path, "PROCARMA Club opens Monday: your first box is free")  # 50
    result = run_maillab_in(tmp_path, ["send", "--from-plan", "--dry-run"])
    assert result.returncode == 0


def test_from_plan_that_is_not_json_stops_with_one_sentence_and_exit_2(tmp_path: Path) -> None:
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "plan.json").write_text("not json")
    result = run_maillab_in(tmp_path, ["send", "--from-plan", "--dry-run"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_localhost_address_is_allowed() -> None:
    assert maillab.check_address("http://localhost:4000") == []


def test_127_0_0_1_address_is_allowed() -> None:
    assert maillab.check_address("http://127.0.0.1:4000") == []


def test_resend_api_address_is_refused() -> None:
    assert len(maillab.check_address("https://api.resend.com")) == 1


def test_lookalike_localhost_address_is_refused() -> None:
    assert len(maillab.check_address("http://localhost.evil.com")) == 1


def test_resend_dev_and_example_com_recipients_are_allowed() -> None:
    assert maillab.check_recipient("delivered@resend.dev") == []
    assert maillab.check_recipient("ayesha.khan@example.com") == []


def test_gmail_recipient_is_refused() -> None:
    assert len(maillab.check_recipient("sara.ali@gmail.com")) == 1


def test_lookalike_resend_dev_recipient_is_refused() -> None:
    assert len(maillab.check_recipient("x@resend.dev.evil.io")) == 1


GOOD_GET_ANSWER = {"id": "fake-1", "status": "delivered", "created_at": "2026-11-29T21:56:43.516Z"}
GOOD_POST_ANSWER = {"id": "fake-1"}
KEY = "2026-11-30-delivered@resend.dev"  # the Idempotency-Key: run date and address


def fake_resend(
    seen: list[httpx.Request],
    get_answer: dict[str, str] = GOOD_GET_ANSWER,
    post_status: int = 200,
    post_answer: dict[str, str] = GOOD_POST_ANSWER,
    get_status: int = 200,
) -> httpx.Client:
    # A client whose "server" is this function: it records each request and answers
    # like the practice server. Nothing goes over the network.
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "POST":
            return httpx.Response(post_status, json=post_answer)
        return httpx.Response(get_status, json=get_answer)

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_send_email_posts_from_to_subject_and_text_with_the_bearer_key() -> None:
    seen: list[httpx.Request] = []
    sent = maillab.send_email(fake_resend(seen), "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi Friend,", KEY)
    assert len(seen) == 1
    assert seen[0].method == "POST"
    assert str(seen[0].url) == "http://localhost:4000/emails"
    assert seen[0].headers["Authorization"] == "Bearer re_practice"
    assert json.loads(seen[0].content) == {
        "from": "onboarding@resend.dev",
        "to": "delivered@resend.dev",
        "subject": "Hello",
        "text": "Hi Friend,",
    }
    assert sent.status_code == 200
    assert sent.id == "fake-1"


def test_send_email_refuses_a_non_localhost_address_without_a_request() -> None:
    seen: list[httpx.Request] = []
    refused = False
    try:
        maillab.send_email(fake_resend(seen), "https://api.resend.com", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    except maillab.RefusedError:
        refused = True
    assert refused
    assert len(seen) == 0


def test_send_email_refuses_a_gmail_recipient_without_a_request() -> None:
    seen: list[httpx.Request] = []
    refused = False
    try:
        maillab.send_email(fake_resend(seen), "http://localhost:4000", "re_practice", "sara.ali@gmail.com", "Hello", "Hi", KEY)
    except maillab.RefusedError:
        refused = True
    assert refused
    assert len(seen) == 0


def test_get_status_reads_the_email_back() -> None:
    seen: list[httpx.Request] = []
    status = maillab.get_status(fake_resend(seen), "http://localhost:4000", "re_practice", "fake-1")
    assert status == "delivered"
    assert seen[0].method == "GET"
    assert str(seen[0].url) == "http://localhost:4000/emails/fake-1"
    assert seen[0].headers["Authorization"] == "Bearer re_practice"


def test_send_one_refuses_a_non_localhost_address() -> None:
    # .invalid never resolves, so even a broken guard could not reach a real server.
    env = dict(os.environ)
    env["RESEND_API_URL"] = "https://api.resend.invalid"
    result = subprocess.run(
        ["uv", "run", "maillab", "send-one", "issues/issue-01.md", "--to", "delivered@resend.dev"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "api.resend.invalid" in result.stdout
    assert "Traceback" not in result.stderr


def test_send_one_refuses_a_gmail_recipient() -> None:
    result = run_maillab(["send-one", "issues/issue-01.md", "--to", "sara.ali@gmail.com"])
    assert result.returncode == 2
    assert len(result.stdout.splitlines()) == 1
    assert "sara.ali@gmail.com" in result.stdout
    assert "Traceback" not in result.stderr


def test_created_time_prints_in_utc_without_milliseconds() -> None:
    record = maillab.get_email(fake_resend([]), "http://localhost:4000", "re_practice", "fake-1")
    assert maillab.created_text(record.created_at) == "2026-11-29 21:56:43 UTC"


def test_an_answer_without_created_at_is_a_bad_answer() -> None:
    bad = False
    message = ""
    try:
        maillab.get_email(fake_resend([], {"id": "fake-1", "status": "delivered"}), "http://localhost:4000", "re_practice", "fake-1")
    except maillab.BadAnswerError as error:
        bad = True
        message = str(error)
    assert bad
    assert "created_at" in message


def test_a_200_answer_without_id_is_a_bad_answer() -> None:
    bad = False
    message = ""
    try:
        maillab.send_email(fake_resend([], post_answer={}), "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    except maillab.BadAnswerError as error:
        bad = True
        message = str(error)
    assert bad
    assert "id" in message


def test_a_422_answer_keeps_the_server_message() -> None:
    client = fake_resend([], post_status=422, post_answer={"message": "Invalid to field"})
    sent = maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    assert sent.status_code == 422
    assert sent.message == "Invalid to field"


def test_a_422_answer_without_message_says_no_message_given() -> None:
    client = fake_resend([], post_status=422, post_answer={})
    sent = maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    assert sent.status_code == 422
    assert sent.message == "no message given"


def test_a_422_answer_is_never_retried() -> None:
    seen: list[httpx.Request] = []
    client = fake_resend(seen, post_status=422, post_answer={"message": "Missing required field: subject"})
    maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "", "Hi", KEY)
    assert len(seen) == 1


def test_a_404_answer_says_the_id_is_unknown() -> None:
    client = fake_resend([], get_status=404, get_answer={"message": "Email not found"})
    unknown = False
    message = ""
    try:
        maillab.get_email(client, "http://localhost:4000", "re_practice", "does-not-exist")
    except maillab.UnknownIdError as error:
        unknown = True
        message = str(error)
    assert unknown
    assert message == "The practice server has no email with the id does-not-exist."


def test_send_one_without_a_server_says_it_is_not_running_and_how_to_start_it() -> None:
    # Nothing listens on port 1, so the connection is refused at once.
    env = dict(os.environ)
    env["RESEND_API_URL"] = "http://localhost:1"
    result = subprocess.run(
        ["uv", "run", "maillab", "send-one", "issues/issue-01.md", "--to", "delivered@resend.dev"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 2
    assert result.stdout == (
        "The practice server is not running at http://localhost:1."
        " Start it with: npx emulate@0.12.3 start --service resend\n"
    )
    assert "Traceback" not in result.stderr


def post_status_error(seen: list[httpx.Request], status: int, answer: dict[str, str]) -> str:
    # The sentence send_email raises as a StatusError for this answer, or "" if it raises none.
    client = fake_resend(seen, post_status=status, post_answer=answer)
    try:
        maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY, waits=[0, 0])
    except maillab.StatusError as error:
        return str(error)
    return ""


def get_status_error(status: int, answer: dict[str, str]) -> str:
    # The sentence get_email raises as a StatusError for this answer, or "" if it raises none.
    client = fake_resend([], get_status=status, get_answer=answer)
    try:
        maillab.get_email(client, "http://localhost:4000", "re_practice", "fake-1")
    except maillab.StatusError as error:
        return str(error)
    return ""


def test_a_401_answer_says_to_set_resend_api_key() -> None:
    seen: list[httpx.Request] = []
    answer = {"message": "Missing API key in the authorization header"}
    expected = "The practice server needs a key. Set RESEND_API_KEY and try again."
    assert post_status_error(seen, 401, answer) == expected
    assert len(seen) == 1
    assert get_status_error(401, answer) == expected


def test_a_403_answer_says_the_key_was_refused_with_the_server_message() -> None:
    seen: list[httpx.Request] = []
    answer = {"message": "API key is invalid"}
    expected = "The practice server refused the key in RESEND_API_KEY: API key is invalid"
    assert post_status_error(seen, 403, answer) == expected
    assert len(seen) == 1
    assert get_status_error(403, answer) == expected


def test_a_429_answer_says_wait_after_three_tries() -> None:
    seen: list[httpx.Request] = []
    answer = {"message": "Too many requests"}
    expected = "The practice server says too many requests. Wait a minute and try again."
    assert post_status_error(seen, 429, answer) == expected
    assert len(seen) == 3
    assert get_status_error(429, answer) == expected


def test_a_500_answer_says_the_server_broke_after_three_tries() -> None:
    seen: list[httpx.Request] = []
    answer = {"message": "Internal server error"}
    expected = "The practice server broke (500). Try again later."
    assert post_status_error(seen, 500, answer) == expected
    assert len(seen) == 3
    assert get_status_error(500, answer) == expected


def in_turn(seen: list[httpx.Request], answers: list[str]) -> httpx.MockTransport:
    # A "server" that gives each request the next answer in the list: a status like "500",
    # or "timeout", "dropped" or "refused" for a request that gets no answer.
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        next_answer = answers[len(seen) - 1]
        if next_answer == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if next_answer == "dropped":
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.", request=request)
        if next_answer == "refused":
            raise httpx.ConnectError("Connection refused", request=request)
        if next_answer == "200":
            return httpx.Response(200, json=GOOD_POST_ANSWER)
        return httpx.Response(int(next_answer), json={"message": "fake refusal"})

    return httpx.MockTransport(answer)


def send_in_turn(seen: list[httpx.Request], answers: list[str]) -> maillab.Sent:
    # One send_email against an in_turn server, with no waits between tries.
    client = httpx.Client(transport=in_turn(seen, answers))
    return maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY, waits=[0, 0])


def test_a_500_then_success_returns_the_id_after_two_tries() -> None:
    seen: list[httpx.Request] = []
    sent = send_in_turn(seen, ["500", "200"])
    assert len(seen) == 2
    assert sent.id == "fake-1"


def test_three_500s_stop_after_three_tries() -> None:
    # A 4th try would succeed, so this checks the limit is reached and not passed.
    seen: list[httpx.Request] = []
    message = ""
    try:
        send_in_turn(seen, ["500", "500", "500", "200"])
    except maillab.StatusError as error:
        message = str(error)
    assert len(seen) == 3
    assert message == "The practice server broke (500). Try again later."


def test_three_timeouts_stop_with_one_sentence() -> None:
    # A 4th try would succeed, so this checks the limit is reached and not passed.
    seen: list[httpx.Request] = []
    message = ""
    try:
        send_in_turn(seen, ["timeout", "timeout", "timeout", "200"])
    except maillab.StatusError as error:
        message = str(error)
    assert len(seen) == 3
    assert message == "The practice server did not answer in time. Try again later."


def test_three_dropped_connections_stop_with_one_sentence() -> None:
    seen: list[httpx.Request] = []
    message = ""
    try:
        send_in_turn(seen, ["dropped", "dropped", "dropped", "200"])
    except maillab.StatusError as error:
        message = str(error)
    assert len(seen) == 3
    assert message == "The practice server dropped the connection. Try again later."


def test_a_429_then_success_is_retried() -> None:
    seen: list[httpx.Request] = []
    sent = send_in_turn(seen, ["429", "200"])
    assert len(seen) == 2
    assert sent.id == "fake-1"


def test_a_timeout_then_success_is_retried() -> None:
    seen: list[httpx.Request] = []
    sent = send_in_turn(seen, ["timeout", "200"])
    assert len(seen) == 2
    assert sent.id == "fake-1"


def test_a_dropped_connection_then_success_is_retried() -> None:
    seen: list[httpx.Request] = []
    sent = send_in_turn(seen, ["dropped", "200"])
    assert len(seen) == 2
    assert sent.id == "fake-1"


def test_a_refused_connection_is_never_retried() -> None:
    # Refused means nothing was sent: the server is not running.
    seen: list[httpx.Request] = []
    refused = False
    try:
        send_in_turn(seen, ["refused", "200"])
    except httpx.ConnectError:
        refused = True
    assert refused
    assert len(seen) == 1


def test_each_retry_records_its_try_number_and_wait() -> None:
    # The real waits, 1s then 2s, so this test takes 3 seconds.
    seen: list[httpx.Request] = []
    client = httpx.Client(transport=in_turn(seen, ["500", "429", "200"]))
    sent = maillab.send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    assert sent.retries == [
        maillab.Retry(try_number=2, tries=3, wait=1, reason="The practice server broke (500)."),
        maillab.Retry(try_number=3, tries=3, wait=2, reason="The practice server says too many requests."),
    ]


def test_every_try_carries_the_same_idempotency_key() -> None:
    seen: list[httpx.Request] = []
    send_in_turn(seen, ["500", "200"])
    assert seen[0].headers["Idempotency-Key"] == "2026-11-30-delivered@resend.dev"
    assert seen[1].headers["Idempotency-Key"] == "2026-11-30-delivered@resend.dev"


def test_send_plan_key_is_the_run_date_and_the_address() -> None:
    plan, addresses = plan_for_issue_01()
    seen: list[httpx.Request] = []
    maillab.send_plan(fake_resend(seen), "http://localhost:4000", "re_practice", plan, 0)
    assert len(addresses) == 24
    assert seen[0].headers["Idempotency-Key"] == "2026-12-07-ayesha.khan@example.com"


def test_send_at_once_retries_a_500_with_the_same_key() -> None:
    # One at a time, so the first two requests are both for the first entry. The retry waits 1s.
    plan, addresses = plan_for_issue_01()
    seen: list[httpx.Request] = []
    answers = ["500"]
    for address in addresses:
        answers.append("200")
    client = httpx.AsyncClient(transport=in_turn(seen, answers))
    asyncio.run(maillab.send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0, 1))
    assert len(addresses) == 24
    assert len(seen) == 25
    assert seen[0].headers["Idempotency-Key"] == "2026-12-07-ayesha.khan@example.com"
    assert seen[1].headers["Idempotency-Key"] == "2026-12-07-ayesha.khan@example.com"


def test_a_retry_line_names_the_entry_try_and_wait() -> None:
    retry = maillab.Retry(try_number=2, tries=3, wait=1, reason="The practice server broke (500).")
    sent = maillab.Sent(status_code=200, id="fake-1", message="", retries=[retry])
    assert maillab.commands.retry_lines(3, sent) ==["entry 3, retry 2 of 3 after 1s: The practice server broke (500)."]


def test_the_real_service_is_never_asked_so_it_can_never_answer_401() -> None:
    # This fake would answer 401 like the real service with a practice key, if it were ever asked.
    seen: list[httpx.Request] = []
    answer = {"message": "API key is invalid"}
    client = fake_resend(seen, get_answer=answer, post_status=401, post_answer=answer, get_status=401)
    post_refused = False
    get_refused = False
    try:
        maillab.send_email(client, "https://api.resend.com", "re_practice", "delivered@resend.dev", "Hello", "Hi", KEY)
    except maillab.RefusedError:
        post_refused = True
    try:
        maillab.get_email(client, "https://api.resend.com", "re_practice", "fake-1")
    except maillab.RefusedError:
        get_refused = True
    assert post_refused
    assert get_refused
    assert len(seen) == 0


def plan_for_issue_01() -> tuple[maillab.Plan, list[str]]:
    # The plan for issue 01 on 2026-12-07, and every subscriber's address in the CSV's order.
    run_date = date.fromisoformat("2026-12-07")
    subscribers = maillab.read_subscribers(path, run_date).subscribers
    plan = maillab.make_plan(maillab.read_issue("issues/issue-01.md"), subscribers, run_date)
    addresses: list[str] = []
    for subscriber in subscribers:
        addresses.append(subscriber.email)
    return plan, addresses


def fake_async_resend(first: str, counts: dict[str, int]) -> httpx.AsyncClient:
    # An async "server" that answers id-<to>. It keeps how many requests are inside it now
    # and the most there ever were. The first address answers slowest, so answers come back
    # out of the plan's order.
    async def answer(request: httpx.Request) -> httpx.Response:
        to = json.loads(request.content)["to"]
        counts["now"] = counts["now"] + 1
        counts["most"] = max(counts["most"], counts["now"])
        if to == first:
            await asyncio.sleep(0.05)
        else:
            await asyncio.sleep(0.01)
        counts["now"] = counts["now"] - 1
        return httpx.Response(200, json={"id": "id-" + to})

    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


def test_send_at_once_keeps_the_plan_order() -> None:
    plan, addresses = plan_for_issue_01()
    client = fake_async_resend(addresses[0], {"now": 0, "most": 0})
    results = asyncio.run(maillab.send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0.01, 5))
    ids: list[str] = []
    for sent in results:
        ids.append(sent.id)
    assert len(ids) == 24
    assert ids[0] == "id-ayesha.khan@example.com"
    expected: list[str] = []
    for address in addresses:
        expected.append("id-" + address)
    assert ids == expected


def test_send_at_once_never_runs_more_than_5() -> None:
    plan, addresses = plan_for_issue_01()
    counts = {"now": 0, "most": 0}
    client = fake_async_resend(addresses[0], counts)
    asyncio.run(maillab.send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0.01, 5))
    assert counts["most"] == 5


def trouble_server(troubles: dict[str, list[str]]) -> httpx.MockTransport:
    # A "server" that answers id-<to>, so each id shows whose email it was.
    # An address in troubles first gets its answers in turn: a status like "500", or "timeout".
    # When its list runs out it gets 200. A 422 is never retried, so ["422"] refuses it for good.
    tries: dict[str, int] = {}

    def answer(request: httpx.Request) -> httpx.Response:
        to = json.loads(request.content)["to"]
        tries[to] = tries.get(to, 0) + 1
        answers = troubles.get(to, [])
        if tries[to] <= len(answers):
            next_answer = answers[tries[to] - 1]
            if next_answer == "timeout":
                raise httpx.ReadTimeout("timed out", request=request)
            return httpx.Response(int(next_answer), json={"message": "trouble for the test"})
        return httpx.Response(200, json={"id": "id-" + to})

    return httpx.MockTransport(answer)


def send_all_24_into(folder: Path, troubles: dict[str, list[str]]) -> None:
    # Sends issue 01 to all 24 subscribers through the trouble server, then writes folder/outbox/sent.json.
    plan, addresses = plan_for_issue_01()
    client = httpx.Client(transport=trouble_server(troubles))
    results = maillab.send_plan(client, "http://localhost:4000", "re_practice", plan, 0)
    maillab.write_sent_log(maillab.make_sent_log(plan, results), folder / "outbox" / "sent.json")


def run_report_in(folder: Path) -> subprocess.CompletedProcess[str]:
    # Runs "maillab report" inside folder, with a copy of the subscribers.
    (folder / "data").mkdir()
    (folder / "data" / "subscribers.csv").write_text(Path("data/subscribers.csv").read_text())
    return run_maillab_in(folder, ["report", "--run-date", "2026-12-07"])


def change_sent_log(folder: Path, number: int, field: str, value: str) -> None:
    # Changes one field of email number (1 is the first) in folder/outbox/sent.json, as if edited by hand.
    sent_file = folder / "outbox" / "sent.json"
    sent = json.loads(sent_file.read_text())
    sent["emails"][number - 1][field] = value
    sent_file.write_text(json.dumps(sent, indent=2))


def test_send_writes_each_emails_id_recipient_and_status(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {})
    sent = json.loads((tmp_path / "outbox" / "sent.json").read_text())
    assert len(sent["emails"]) == 24
    assert sent["emails"][0] == {"id": "id-ayesha.khan@example.com", "recipient": "ayesha.khan@example.com", "status": 200, "tries": 1}


def test_report_after_sending_to_all_24_says_8_per_group_and_no_failures(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {})
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == ["daily-drinkers: 8", "gift-buyers: 8", "tea-curious: 8", "No failures."]
    assert result.returncode == 0


def test_report_with_one_refused_email_counts_7_and_names_the_failure(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {"tom.becker@example.com": ["422"]})
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == [
        "daily-drinkers: 8",
        "gift-buyers: 7",
        "tea-curious: 8",
        "tom.becker@example.com - failed with status 422",
    ]
    assert result.returncode == 1


def test_report_with_a_whole_group_refused_still_prints_it_with_0(tmp_path: Path) -> None:
    # Every gift-buyer in the CSV, in the CSV's order.
    gift_buyers: list[str] = []
    troubles: dict[str, list[str]] = {}
    for subscriber in maillab.read_subscribers(path, date.fromisoformat("2026-12-07")).subscribers:
        if subscriber.group == "gift-buyers":
            gift_buyers.append(subscriber.email)
            troubles[subscriber.email] = ["422"]
    send_all_24_into(tmp_path, troubles)
    result = run_report_in(tmp_path)
    expected = ["daily-drinkers: 8", "gift-buyers: 0", "tea-curious: 8"]
    for address in gift_buyers:
        expected.append(address + " - failed with status 422")
    assert len(gift_buyers) == 8
    assert result.stdout.splitlines() == expected
    assert result.returncode == 1


def test_report_with_a_recipient_who_is_not_a_subscriber_names_it_and_prints_no_counts(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {})
    change_sent_log(tmp_path, 3, "recipient", "stranger@example.com")
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == ["email 3, recipient - stranger@example.com is not a subscriber"]
    assert result.returncode == 1


def test_report_with_a_status_that_is_not_a_number_names_email_1_status(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {})
    change_sent_log(tmp_path, 1, "status", "ok")
    result = run_report_in(tmp_path)
    lines = result.stdout.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("email 1, status - ")
    assert result.returncode == 1


def test_report_of_a_sent_log_that_is_not_json_says_send_again_and_exit_2(tmp_path: Path) -> None:
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "sent.json").write_text("not json")
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == ["outbox/sent.json is not JSON. Send again to write it: uv run maillab send <issue> --latency 0.3"]
    assert result.returncode == 2
    assert "Traceback" not in result.stderr


def test_report_with_no_sent_log_yet_says_send_first_and_exit_2(tmp_path: Path) -> None:
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == ["No outbox/sent.json yet. Send first: uv run maillab send <issue> --latency 0.3"]
    assert result.returncode == 2
    assert "Traceback" not in result.stderr


LUCAS_ALWAYS_500 = {"lucas.moreau@example.com": ["500", "500", "500"]}  # a 4th try would be taken


def test_send_keeps_going_after_an_email_fails_3_times(tmp_path: Path) -> None:
    # The real waits, 1s then 2s, so this test takes 3 seconds.
    send_all_24_into(tmp_path, LUCAS_ALWAYS_500)
    emails = json.loads((tmp_path / "outbox" / "sent.json").read_text())["emails"]
    assert len(emails) == 24
    assert emails[3] == {"id": "", "recipient": "lucas.moreau@example.com", "status": 500, "tries": 3}
    assert emails[4]["status"] == 200
    assert emails[4]["tries"] == 1


def test_report_after_an_email_fails_3_times_counts_7_and_says_after_3_tries(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, LUCAS_ALWAYS_500)
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == [
        "daily-drinkers: 8",
        "gift-buyers: 8",
        "tea-curious: 7",
        "lucas.moreau@example.com - failed with status 500 after 3 tries",
    ]
    assert result.returncode == 1


def test_report_after_no_answer_3_times_says_failed_with_no_answer(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {"lucas.moreau@example.com": ["timeout", "timeout", "timeout"]})
    emails = json.loads((tmp_path / "outbox" / "sent.json").read_text())["emails"]
    assert emails[3] == {"id": "", "recipient": "lucas.moreau@example.com", "status": 0, "tries": 3}
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == [
        "daily-drinkers: 8",
        "gift-buyers: 8",
        "tea-curious: 7",
        "lucas.moreau@example.com - failed with no answer after 3 tries",
    ]
    assert result.returncode == 1


def test_report_lists_an_email_that_was_sent_on_a_retry(tmp_path: Path) -> None:
    send_all_24_into(tmp_path, {"priya.nair@example.com": ["500"]})
    result = run_report_in(tmp_path)
    assert result.stdout.splitlines() == [
        "daily-drinkers: 8",
        "gift-buyers: 8",
        "tea-curious: 8",
        "priya.nair@example.com - sent on try 2",
        "No failures.",
    ]
    assert result.returncode == 0


def test_send_at_once_keeps_going_after_an_email_fails_3_times() -> None:
    plan, addresses = plan_for_issue_01()
    client = httpx.AsyncClient(transport=trouble_server(LUCAS_ALWAYS_500))
    results = asyncio.run(maillab.send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0, 5))
    assert len(results) == 24
    assert results[3].status_code == 500
    assert len(results[3].retries) == 2
    assert results[4].status_code == 200


def test_send_plan_stops_at_a_401() -> None:
    # A key problem fails every email the same way, so the send stops at the first one.
    plan, addresses = plan_for_issue_01()
    seen: list[httpx.Request] = []
    client = fake_resend(seen, post_status=401, post_answer={"message": "Missing API key"})
    stopped = False
    try:
        maillab.send_plan(client, "http://localhost:4000", "re_practice", plan, 0)
    except maillab.StatusError:
        stopped = True
    assert stopped
    assert len(seen) == 1


# Three rows copied from data/subscribers.csv: two tea-curious (Ayesha, Lucas) and one gift-buyer (Tom).
FEW_SUBSCRIBERS = (
    "first_name,last_name,email,group,joined_on,consent\n"
    + "Ayesha,Khan,ayesha.khan@example.com,tea-curious,2026-09-14,waitlist form\n"
    + "Tom,Becker,tom.becker@example.com,gift-buyers,2026-09-22,waitlist form\n"
    + "Lucas,Moreau,lucas.moreau@example.com,tea-curious,2026-08-17,waitlist form\n"
)


def test_subscribers_counts_the_file_given_with_subscribers(tmp_path: Path) -> None:
    (tmp_path / "few.csv").write_text(FEW_SUBSCRIBERS)
    result = run_maillab_in(tmp_path, ["subscribers", "--subscribers", "few.csv", "--run-date", "2026-12-07"])
    assert result.stdout.splitlines() == ["Total: 3", "gift-buyers: 1", "tea-curious: 2"]
    assert result.returncode == 0


def test_send_dry_run_plans_for_the_file_given_with_subscribers(tmp_path: Path) -> None:
    # run_send_in also copies all 24 subscribers into data/, so 3 entries means --subscribers won.
    (tmp_path / "few.csv").write_text(FEW_SUBSCRIBERS)
    run_send_in(tmp_path, Path("issues/issue-01.md").read_text(), ["--dry-run", "--run-date", "2026-12-07", "--subscribers", "few.csv"])
    plan = json.loads((tmp_path / "outbox" / "plan.json").read_text())
    recipients: list[str] = []
    for entry in plan["entries"]:
        recipients.append(entry["to"])
    assert recipients == ["ayesha.khan@example.com", "tom.becker@example.com", "lucas.moreau@example.com"]


def test_send_one_reads_the_file_given_with_subscribers(tmp_path: Path) -> None:
    # Port 1 has no server, so nothing can be sent. Reading the missing file stops it first.
    env = dict(os.environ)
    env["RESEND_API_URL"] = "http://localhost:1"
    missing = str(tmp_path / "nowhere.csv")
    result = subprocess.run(
        ["uv", "run", "maillab", "send-one", "issues/issue-01.md", "--to", "delivered@resend.dev", "--subscribers", missing],
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 2
    assert "nowhere.csv" in result.stdout
    assert "localhost:1" not in result.stdout
    assert "Traceback" not in result.stderr


def test_report_groups_by_the_file_given_with_subscribers(tmp_path: Path) -> None:
    (tmp_path / "few.csv").write_text(FEW_SUBSCRIBERS)
    (tmp_path / "outbox").mkdir()
    emails: list[dict[str, object]] = []
    for address in ["ayesha.khan@example.com", "tom.becker@example.com", "lucas.moreau@example.com"]:
        emails.append({"id": "id-" + address, "recipient": address, "status": 200, "tries": 1})
    (tmp_path / "outbox" / "sent.json").write_text(json.dumps({"emails": emails}))
    result = run_maillab_in(tmp_path, ["report", "--run-date", "2026-12-07", "--subscribers", "few.csv"])
    assert result.stdout.splitlines() == ["gift-buyers: 1", "tea-curious: 2", "No failures."]
    assert result.returncode == 0


def run_guard_on(text: str) -> subprocess.CompletedProcess[str]:
    # Runs "maillab guard" and sends text on its standard input, the way a Claude Code hook does.
    return subprocess.run(["uv", "run", "maillab", "guard"], input=text, capture_output=True, text=True)


def run_guard(tool_name: str, tool_input: dict[str, object]) -> subprocess.CompletedProcess[str]:
    # A PreToolUse hook's tool call, as Claude Code sends it.
    call = {"session_id": "test", "hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": tool_input}
    return run_guard_on(json.dumps(call))


def test_guard_blocks_a_real_persons_address() -> None:
    # sara.ali@gmail.com is outside @example.com on purpose: the guard must reject it.
    result = run_guard("mcp__resend__send-email", {"from": "onboarding@resend.dev", "to": ["sara.ali@gmail.com"], "subject": "Hi", "text": "Hi"})
    assert result.returncode == 2
    assert result.stderr.splitlines() == ["sara.ali@gmail.com is not at @example.com or @resend.dev, so it will not be sent to."]


def test_guard_allows_a_resend_dev_address() -> None:
    result = run_guard("mcp__resend__send-email", {"from": "onboarding@resend.dev", "to": ["delivered@resend.dev"], "subject": "Hi", "text": "Hi"})
    assert result.returncode == 0
    assert result.stderr == ""


def test_guard_allows_another_tool() -> None:
    result = run_guard("Bash", {"command": "ls"})
    assert result.returncode == 0
    assert result.stderr == ""


def test_guard_reports_every_bad_cc_and_bcc_address() -> None:
    # Both addresses are outside @example.com on purpose: the guard must reject them.
    tool_input: dict[str, object] = {
        "from": "onboarding@resend.dev",
        "to": ["delivered@resend.dev"],
        "cc": ["sara.ali@gmail.com"],
        "bcc": ["omar.farooq@yahoo.com"],
        "subject": "Hi",
        "text": "Hi",
    }
    result = run_guard("mcp__resend__send-email", tool_input)
    assert result.returncode == 2
    assert result.stderr.splitlines() == [
        "sara.ali@gmail.com is not at @example.com or @resend.dev, so it will not be sent to.",
        "omar.farooq@yahoo.com is not at @example.com or @resend.dev, so it will not be sent to.",
    ]


def test_guard_checks_every_email_in_a_batch() -> None:
    # sara.ali@gmail.com is outside @example.com on purpose: the guard must reject it.
    emails = [
        {"from": "onboarding@resend.dev", "to": ["delivered@resend.dev"], "subject": "Hi", "text": "Hi"},
        {"from": "onboarding@resend.dev", "to": ["sara.ali@gmail.com"], "subject": "Hi", "text": "Hi"},
    ]
    result = run_guard("send-batch-emails", {"emails": emails})
    assert result.returncode == 2
    assert result.stderr.splitlines() == ["sara.ali@gmail.com is not at @example.com or @resend.dev, so it will not be sent to."]


def test_guard_blocks_input_that_is_not_json() -> None:
    result = run_guard_on("not json")
    assert result.returncode == 2
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_guard_blocks_a_to_that_is_not_a_list() -> None:
    result = run_guard("mcp__resend__send-email", {"from": "onboarding@resend.dev", "to": "delivered@resend.dev", "subject": "Hi", "text": "Hi"})
    assert result.returncode == 2
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_guard_blocks_json_that_is_not_a_tool_call() -> None:
    result = run_guard_on("{}")
    assert result.returncode == 2
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_guard_blocks_a_batch_whose_emails_is_not_a_list() -> None:
    result = run_guard("send-batch-emails", {"emails": "delivered@resend.dev"})
    assert result.returncode == 2
    assert len(result.stderr.splitlines()) == 1
    assert "Traceback" not in result.stderr


def test_guard_blocks_input_that_is_not_text() -> None:
    # data/binary.csv holds bytes that are not text.
    with open("data/binary.csv") as file:
        result = subprocess.run(["uv", "run", "maillab", "guard"], stdin=file, capture_output=True, text=True)
    assert result.returncode == 2
    assert result.stderr.splitlines() == ["The hook's input is not text, so the tool call is blocked."]
    assert result.stdout == ""
