"""The events vukery posts, read from its code, and which each named thing in a game posts."""

from vukery.event_names import NUMBERED, POSTS, posted, vukerys_own
from vukery.testing import expect


def describe_what_vukery_posts():
    def it_finds_events_whose_names_are_put_together():
        found = posted()
        expect(found).to_contain("mode_{}_started")        # a value a method is called with
        expect(found).to_contain("sw_{}_inactive")         # one of two, set in the function
        expect(found).to_contain("drop_target_{}_down")    # one of two, in the f-string
        expect(found).to_contain("match_no_match")         # one of two names
        expect(found).to_contain("{}_advanced")            # a name and a string, added

    def it_says_which_are_whole():
        expect(vukerys_own()).to_contain("extra_ball_awarded")
        expect(vukerys_own()).not_to_contain("extra_ball_{}_awarded")


def describe_what_each_thing_posts():
    def it_has_every_event_with_a_name_in_it():
        named = {event for event in posted() if "{}" in event}
        listed = {event for events in POSTS.values() for event in events} | set(NUMBERED)
        expect(sorted(named - listed)).to_equal([])     # vukery posts it: who does?
        expect(sorted(listed - named)).to_equal([])     # nothing posts it anymore
