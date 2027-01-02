"""Coming from MPF says what every one of MPF's config sections becomes."""

import re
from pathlib import Path

from vukery.testing import expect

PAGE = Path(__file__).parents[1] / "docs" / "getting-started" / "coming-from-mpf.md"

# MPF 0.57's sections a machine or a mode's config can have (its config_spec.yaml)
MPF_SECTIONS = re.findall(r"\w+", """
    accelerometers accruals achievement_groups achievements assets auditor autofire_coils
    ball_devices ball_holds ball_routings ball_saves bcp blinkenlight_player blinkenlights blocking
    bus_player coil_player coils combo_switches config counters credits custom_code data_manager
    dc_motors digital_outputs digital_score_reels display_light_player displays diverters dmds
    drop_target_banks drop_targets dual_wound_coils event_player extra_ball_groups extra_balls
    fadecandy fast fast_stepper_settings file_shows flasher_player flippers game hardware
    hardware_benchmark hardware_sound_player hardware_sound_systems high_score info_lights
    kickbacks light_player light_rings light_segment_displays light_settings light_stripes lights
    lisy logging machine machine_vars magnets mode mode_settings modes motors mpf multiball_locks
    multiballs mypinballs named_colors neoseg_displays open_pixel_control opp osc p_roc
    pin2dmd pkone player_vars playfield_transfers playfields plugins pololu_maestro pololu_tic psus
    queue_event_player queue_relay_player random_event_player raspberry_pi rgb_dmds rpi_dmd
    score_queue_player score_queues score_reel_groups score_reels segment_display_player
    segment_displays sequence_shots sequences servo_controllers servos settings shakers shot_groups
    shot_profiles shots show_player show_pools show_queues shows slide_player smart_virtual
    smartmatrix snux sound_player sound_pools speedometers spi_bit_bang spike spinners
    state_machines steppers switch_player switches system11 text_strings text_ui tilt
    timed_switches timers trinamics_steprocker variable_player video_pools videos
    virtual_platform_start_active_switches virtual_segment_display_connector vpe widget_player
    window zedmd
""")


def every_mpf_section() -> str:
    text = PAGE.read_text()
    found = re.search(r"^## Every MPF section\n(.*?)(?=^## )", text, re.DOTALL | re.MULTILINE)
    return found.group(1) if found else ""


def describe_every_mpf_section():
    def it_says_what_each_becomes():
        table = every_mpf_section()
        missing = [name for name in MPF_SECTIONS if f"`{name}:`" not in table]
        expect(missing).to_equal([])
