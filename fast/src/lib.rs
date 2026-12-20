use pyo3::prelude::*;
use std::collections::HashSet;

const PREFIXES: &[&str] = &[
    "وبال", "وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك",
];

fn arabic_tokens(text: &str) -> Vec<String> {
    let mut words = Vec::new();
    let mut word = String::new();
    for ch in text.chars() {
        let normalized = match ch {
            '\u{064b}'..='\u{065f}' | '\u{0670}' | '\u{0640}' => continue,
            'أ' | 'إ' | 'آ' | 'ٱ' => 'ا',
            'ؤ' => 'و',
            'ئ' | 'ى' => 'ي',
            'ة' => 'ه',
            other => other,
        };
        if matches!(normalized, '\u{0621}'..='\u{064a}' | '\u{0671}'..='\u{06d3}') {
            word.push(normalized);
        } else if !word.is_empty() {
            words.push(std::mem::take(&mut word));
        }
    }
    if !word.is_empty() {
        words.push(word);
    }
    words
}

fn strip_al(word: &str) -> &str {
    if word.chars().count() > 4 {
        word.strip_prefix("ال").unwrap_or(word)
    } else {
        word
    }
}

fn matches_keyword(keyword: &str, token: &str) -> bool {
    let simple = strip_al(keyword);
    let matches = |candidate| {
        candidate == keyword
            || candidate == simple
            || strip_al(candidate) == keyword
            || strip_al(candidate) == simple
    };
    matches(token)
        || PREFIXES.iter().any(|prefix| {
            token
                .strip_prefix(*prefix)
                .is_some_and(|rest| rest.chars().count() >= 3 && matches(rest))
        })
}

#[pyfunction]
fn ar_hits(question: &str, keywords: Vec<String>) -> (usize, Vec<String>) {
    let words = arabic_tokens(question);
    let lower = question.to_lowercase();
    let latin: HashSet<&str> = lower
        .split(|ch: char| !(ch.is_ascii_lowercase() || ch.is_ascii_digit()))
        .filter(|word| !word.is_empty())
        .collect();
    let mut score = 0;
    let mut found = Vec::new();
    for original in &keywords {
        let keyword = original.trim_start_matches('!');
        let strong = keyword != original;
        if !keyword.is_empty()
            && keyword
                .bytes()
                .all(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit())
        {
            if latin.contains(keyword) {
                score += if strong { 2 } else { 1 };
                found.push(keyword.to_owned());
            }
            continue;
        }
        let parts = arabic_tokens(keyword);
        if !parts.is_empty()
            && words.windows(parts.len()).any(|window| {
                parts
                    .iter()
                    .zip(window.iter())
                    .all(|(key, token)| matches_keyword(key, token))
            })
        {
            score += if strong || parts.len() > 1 { 2 } else { 1 };
            found.push(keyword.to_owned());
        }
    }
    (score, found)
}

#[pymodule]
fn jarvis_fast(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(ar_hits, module)?)?;
    Ok(())
}
