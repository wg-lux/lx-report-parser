use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

fn normalize_report_text_impl(text: &str) -> String {
    let normalized = text.replace("\r\n", "\n").replace('\r', "\n");
    let mut lines: Vec<String> = Vec::new();
    for raw_line in normalized.lines() {
        let compact = raw_line.split_whitespace().collect::<Vec<_>>().join(" ");
        if !compact.is_empty() || lines.last().is_some_and(|line| !line.is_empty()) {
            lines.push(compact);
        }
    }
    if lines.last().is_some_and(|line| line.is_empty()) {
        lines.pop();
    }
    lines.join("\n")
}

fn is_section_header(line: &str) -> bool {
    let trimmed = line.trim();
    if trimmed.len() < 3 || trimmed.len() > 96 {
        return false;
    }

    if trimmed.ends_with(':') {
        return true;
    }

    let letters: Vec<char> = trimmed.chars().filter(|ch| ch.is_alphabetic()).collect();
    if letters.len() < 3 {
        return false;
    }

    let uppercase = letters.iter().filter(|ch| ch.is_uppercase()).count();
    uppercase * 100 / letters.len() >= 80
}

fn extract_report_sections_impl(text: &str) -> Vec<(String, String)> {
    sections_from_normalized(&normalize_report_text_impl(text))
}

fn sections_from_normalized(normalized: &str) -> Vec<(String, String)> {
    let mut sections = Vec::new();
    let mut title = "report";
    let mut lines = Vec::new();
    for line in normalized.lines() {
        if is_section_header(line) {
            if !lines.is_empty() {
                sections.push((title, std::mem::take(&mut lines)));
            }
            title = line.trim_end_matches(':').trim_end();
        } else {
            lines.push(line);
        }
    }
    if !lines.is_empty() {
        sections.push((title, lines));
    }
    if sections.is_empty() && !normalized.is_empty() {
        return vec![("report".to_string(), normalized.to_string())];
    }

    sections
        .into_iter()
        .map(|(title, lines)| (title.to_string(), lines.join("\n").trim().to_string()))
        .filter(|(_, body)| !body.is_empty())
        .collect()
}

fn report_text_stats_impl(text: &str) -> (usize, usize, usize) {
    let normalized = normalize_report_text_impl(text);
    (
        normalized.chars().count(),
        normalized.split_whitespace().count(),
        normalized.lines().count(),
    )
}

fn build_report_prompt_impl(report_text: &str, schema_json: &str) -> String {
    let normalized = normalize_report_text_impl(report_text);
    let sections = sections_from_normalized(&normalized)
        .into_iter()
        .map(|(title, body)| format!("## {title}\n{body}"))
        .collect::<Vec<_>>()
        .join("\n\n");

    format!(
        "Parse the medical report into the requested STANDARD.md structure.\n\
         Use only facts present in the report text. If a value is not present, \
         use null, an empty list, or status \"unknown\". Preserve short evidence \
         fragments for findings, classifications, requirements, and interventions.\n\n\
         The target structure separates terminology-level concepts from \
         patient-instance observations: examinations, findings, classifications, \
         classification types, classification choices, requirements, and \
         interventions.\n\n\
         Return exactly one JSON object that validates against this JSON schema:\n\
         {schema_json}\n\n\
         Normalized report text:\n\
         {normalized}\n\n\
         Detected sections:\n\
         {sections}"
    )
}

fn extract_json_object_impl(text: &str) -> Option<String> {
    let start = text.find('{')?;
    let mut depth = 0;
    let mut in_string = false;
    let mut escaped = false;
    for (idx, ch) in text[start..].char_indices() {
        match ch {
            _ if escaped => escaped = false,
            '\\' if in_string => escaped = true,
            '"' => in_string = !in_string,
            _ if in_string => (),
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth == 0 {
                    return Some(text[start..=start + idx].to_string());
                }
            }
            _ => (),
        }
    }
    None
}

#[pyfunction]
fn normalize_report_text(py: Python<'_>, text: &str) -> PyResult<String> {
    let owned = text.to_string();
    Ok(py.allow_threads(move || normalize_report_text_impl(&owned)))
}

#[pyfunction]
fn extract_report_sections(py: Python<'_>, text: &str) -> PyResult<Vec<(String, String)>> {
    let owned = text.to_string();
    Ok(py.allow_threads(move || extract_report_sections_impl(&owned)))
}

#[pyfunction]
fn report_text_stats(py: Python<'_>, text: &str) -> PyResult<(usize, usize, usize)> {
    let owned = text.to_string();
    Ok(py.allow_threads(move || report_text_stats_impl(&owned)))
}

#[pyfunction]
fn build_report_prompt(py: Python<'_>, report_text: &str, schema_json: &str) -> PyResult<String> {
    let owned_report = report_text.to_string();
    let owned_schema = schema_json.to_string();
    Ok(py.allow_threads(move || build_report_prompt_impl(&owned_report, &owned_schema)))
}

#[pyfunction]
fn extract_json_object(py: Python<'_>, text: &str) -> PyResult<String> {
    let owned = text.to_string();
    py.allow_threads(move || extract_json_object_impl(&owned))
        .ok_or_else(|| PyValueError::new_err("no JSON object found in LLM response"))
}

#[pymodule]
fn report_parser_rust_backend(_py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(normalize_report_text, module)?)?;
    module.add_function(wrap_pyfunction!(extract_report_sections, module)?)?;
    module.add_function(wrap_pyfunction!(report_text_stats, module)?)?;
    module.add_function(wrap_pyfunction!(build_report_prompt, module)?)?;
    module.add_function(wrap_pyfunction!(extract_json_object, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{
        extract_json_object_impl, extract_report_sections_impl, normalize_report_text_impl,
        report_text_stats_impl,
    };

    #[test]
    fn normalizes_line_endings_and_blank_lines() {
        let text = "  A   report\r\n\r\n\r\n  Finding:   present  ";
        assert_eq!(
            normalize_report_text_impl(text),
            "A report\n\nFinding: present"
        );
    }

    #[test]
    fn extracts_simple_colon_sections() {
        let sections = extract_report_sections_impl("Indication:\nPain\nFindings:\nPolyp");
        assert_eq!(sections.len(), 2);
        assert_eq!(sections[0], ("Indication".to_string(), "Pain".to_string()));
        assert_eq!(sections[1], ("Findings".to_string(), "Polyp".to_string()));
    }

    #[test]
    fn reports_text_stats_from_normalized_text() {
        assert_eq!(report_text_stats_impl("One two\nthree"), (13, 3, 2));
    }

    #[test]
    fn extracts_balanced_json_from_wrapped_response() {
        let raw = "```json\n{\"a\": {\"b\": \"}\"}}\n```\ntrailing";
        assert_eq!(
            extract_json_object_impl(raw),
            Some("{\"a\": {\"b\": \"}\"}}".to_string())
        );
    }
}
