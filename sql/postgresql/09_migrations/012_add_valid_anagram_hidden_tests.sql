-- Ensure existing installs have executable tests for the JavaScript anagram mission.
UPDATE public.mission_templates
SET evaluation_config = evaluation_config || jsonb_build_object(
    'function_name', 'isAnagram',
    'test_suite', 'valid_anagram_v1',
    'pass_score', 100,
    'hidden_tests', jsonb_build_array(
        jsonb_build_object('id', 't1', 'input', jsonb_build_object('s', 'anagram', 't', 'nagaram'), 'expected', TRUE),
        jsonb_build_object('id', 't2', 'input', jsonb_build_object('s', 'rat', 't', 'car'), 'expected', FALSE),
        jsonb_build_object('id', 't3', 'input', jsonb_build_object('s', '', 't', ''), 'expected', TRUE),
        jsonb_build_object('id', 't4', 'input', jsonb_build_object('s', 'a', 't', 'a'), 'expected', TRUE),
        jsonb_build_object('id', 't5', 'input', jsonb_build_object('s', 'a', 't', 'b'), 'expected', FALSE)
    )
),
    updated_at = CURRENT_TIMESTAMP
WHERE slug = 'dsa-js-valid-anagram'
  AND evaluation_mode = 'deferred_sandbox';
