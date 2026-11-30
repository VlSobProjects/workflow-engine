"""Two core components by which code confirms what a model named. Roadmap step 20.

A list kept in a file reaches the bus as a list, and a value a model answered with is accepted only
when the text the model was shown carries it as a whole word. Neither knows what is being confirmed:
the `support-ticket-triage` example confirms a ticket identifier with them.
"""

import pytest

from tests.test_adr006_e2e_scan import create_engine
from workflow_engine.actions.modify_param_functions import (
    FILE_NOT_FOUND,
    FILE_NOT_TEXT,
    read_lines_to_list,
)
from workflow_engine.collection_param_handlers import WriteParamMode
from workflow_engine.help_contract.builder import find_help_component
from workflow_engine.validators.output_function_validators import is_output_in_text


@pytest.fixture(autouse=True, scope="module")
def _components_registered(tmp_path_factory):
    create_engine(tmp_path_factory.mktemp("registration"))


class TestReadingAListFromAFile:
    def test_the_lines_of_the_file_become_a_list_in_the_order_of_the_file(self, tmp_path):
        source = tmp_path / "known.txt"
        source.write_text("TCK-2\nTCK-1\nTCK-3\n", encoding="utf-8")

        output = read_lines_to_list(source, "known")

        write = output.param_writes["known"]
        assert (write.mode, write.value, write.allow_overwrite) == (
            WriteParamMode.SET,
            ["TCK-2", "TCK-1", "TCK-3"],
            True,
        )

    def test_the_output_text_is_the_number_of_lines_kept(self, tmp_path):
        source = tmp_path / "known.txt"
        source.write_text("a\nb\n", encoding="utf-8")

        assert read_lines_to_list(source, "known").output_text == "2"

    def test_white_space_around_a_line_is_dropped_and_an_empty_line_is_not_a_member(self, tmp_path):
        source = tmp_path / "known.txt"
        source.write_text("  TCK-1  \n\n\t\nTCK-2\r\n", encoding="utf-8")

        assert read_lines_to_list(source, "known").param_writes["known"].value == ["TCK-1", "TCK-2"]

    def test_a_line_that_occurs_twice_stays_twice(self, tmp_path):
        source = tmp_path / "known.txt"
        source.write_text("a\na\n", encoding="utf-8")

        assert read_lines_to_list(source, "known").param_writes["known"].value == ["a", "a"]

    def test_a_file_with_no_line_gives_an_empty_list_a_guard_can_route_on(self, tmp_path):
        source = tmp_path / "known.txt"
        source.write_text("\n \n", encoding="utf-8")

        output = read_lines_to_list(source, "known")

        assert output.error_code is None
        assert output.output_text == "0"
        assert output.param_writes["known"].value == []

    def test_a_missing_file_is_a_routable_error_and_writes_nothing(self, tmp_path):
        output = read_lines_to_list(tmp_path / "absent.txt", "known")

        assert output.error_code == FILE_NOT_FOUND
        assert output.param_writes == {}

    def test_a_file_that_is_not_text_is_a_routable_error(self, tmp_path):
        source = tmp_path / "known.bin"
        source.write_bytes(b"\xff\xfe\x00\x81")

        assert read_lines_to_list(source, "known").error_code == FILE_NOT_TEXT

    def test_it_is_published_by_the_help(self):
        assert find_help_component("functions", "read_lines_to_list") is not None


class TestAValueConfirmedAgainstTheText:
    TEXT = "Dear Ms Okafor,\nyour request has been registered as TCK-50177.\n(See also order ORD-77120.)"

    def test_a_value_the_text_carries_is_found(self):
        assert is_output_in_text("TCK-50177", self.TEXT)

    def test_a_value_the_text_does_not_carry_is_not_found(self):
        assert not is_output_in_text("TCK-50178", self.TEXT)

    def test_punctuation_around_the_value_does_not_hide_it(self):
        assert is_output_in_text("ORD-77120", self.TEXT)

    def test_a_shorter_value_is_not_found_inside_a_longer_one(self):
        assert not is_output_in_text("TCK-5017", self.TEXT)
        assert not is_output_in_text("CK-50177", self.TEXT)

    def test_a_number_that_stands_after_a_hyphen_is_a_whole_word(self):
        assert is_output_in_text("50177", self.TEXT)

    def test_the_comparison_is_exact_case_included(self):
        assert not is_output_in_text("tck-50177", self.TEXT)

    def test_white_space_around_the_value_is_ignored(self):
        assert is_output_in_text("  TCK-50177\n", self.TEXT)

    @pytest.mark.parametrize("empty", ["", "   ", "\n"])
    def test_an_empty_value_never_occurs(self, empty):
        assert not is_output_in_text(empty, self.TEXT)

    def test_a_value_of_several_words_is_found_as_it_stands(self):
        assert is_output_in_text("has been registered", self.TEXT)
        assert not is_output_in_text("has been register", self.TEXT)

    def test_characters_a_pattern_would_read_are_compared_as_text(self):
        assert is_output_in_text("(See", self.TEXT)
        assert not is_output_in_text("TCK-5017.", self.TEXT)

    def test_letters_of_any_alphabet_bound_a_word(self):
        assert not is_output_in_text("нок", "звонок")
        assert is_output_in_text("звонок", "был звонок.")

    def test_a_text_that_is_not_a_string_is_compared_as_its_text(self):
        assert is_output_in_text("TCK-1", ["TCK-1", "TCK-2"])

    def test_it_is_published_by_the_help(self):
        assert find_help_component("validators", "is_output_in_text") is not None
