"""Fixed, question-independent repair guidance for stage-one validator errors."""
GUIDANCE={
    'schema':'Match the required JSON shape and field types at this path. Use either an exact amount or both range bounds, never both.',
    'raw_json':'Return one complete JSON object with no commentary or duplicate keys.',
    'incomplete_generation':'Return a complete compact JSON object and stop cleanly.',
    'evidence_not_found':'Replace the quote with an exact case-sensitive substring of the original question, including singular or plural form; otherwise remove the unsupported claim.',
    'evidence_occurrence':'Use a valid occurrence number for the exact quote, or cite a longer unique substring.',
    'number_not_supported':'The cited quote must contain this exact count as a supported numeric expression. If it only names levels, list their names; if it gives a range, use amount_min and amount_max with one quote. Do not infer a count.',
    'range_not_supported':'The cited quote must contain this complete numeric range with the stated minimum and maximum. Keep both bounds in one range object, or remove the unsupported claim.',
    'range_order':'A range needs positive bounds with amount_min smaller than amount_max. If only one count is stated, use amount instead.',
    'level_count_below_named_levels':'The stated total cannot be smaller than the number of named levels. Correct the cited total or remove it.',
    'levels_complete_without_levels':'List the named levels with exact quotes, provide an evidenced n_levels total or range, or omit levels_complete.',
    'duplicate_entity_name':'Declare this factor or unit name once. Keep distinct entities separate only when the question supports distinct names.',
    'relationship_role':'Use assigned_to only for an applied factor and observed_on only for a measured, grouping, or blocking factor; otherwise remove the relationship.',
    'unlinked_name':'The relationship target must exactly match one declared unit name. Declare the unit with that name, reuse an existing declared name exactly, or omit an unsupported relationship.',
    'allocation_unit_role':'An applied factor must be assigned_to a declared experimental unit. Correct the unit role or relationship only if the question supports it.',
    'experimental_inside_observation':'An experimental unit cannot be inside an observation unit. Correct the unit roles or nesting direction from the question; do not guess.',
    'unit_cycle':'Unit-inside-unit links must not form a cycle or self link. Correct or remove the unsupported nesting link.',
}

def explain_errors(errors):
    result=[]
    for error in errors:
        code=error['code']
        if code not in GUIDANCE:
            raise ValueError('No fixed guidance for validator code '+code)
        result.append({**error,'guidance':GUIDANCE[code]})
    return result
