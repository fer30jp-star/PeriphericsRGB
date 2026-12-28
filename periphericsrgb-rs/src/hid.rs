//! HID transport: report descriptors, plus raw access on each system ([`Hid`],
//! [`nodes`], [`node_reports`]).

#[cfg(unix)]
mod linux;
#[cfg(unix)]
pub use linux::*;
#[cfg(windows)]
mod windows;
#[cfg(windows)]
pub use windows::*;

/// One HID interface of one device.
#[derive(Clone, Debug)]
pub struct Node {
    pub path: String,
    pub vid: u16,
    pub pid: u16,
    pub name: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Input,
    Output,
    Feature,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ReportInfo {
    pub kind: Kind,
    pub report_id: u8,
    pub usage_page: u32,
    /// Payload bytes, without the report ID.
    pub size: usize,
}

/// Reports declared by a raw HID report descriptor (sizes aggregated per report).
pub fn parse_descriptor(data: &[u8]) -> Vec<ReportInfo> {
    let (mut page, mut rid, mut size, mut count) = (0u32, 0u8, 0u32, 0u32);
    let mut stack = Vec::new();
    let mut out: Vec<(Kind, u8, u32, u32)> = Vec::new();
    let mut i = 0;
    while i < data.len() {
        let b0 = data[i];
        let n = match b0 & 3 { 3 => 4, x => x as usize };
        let (btype, tag) = ((b0 >> 2) & 3, (b0 >> 4) & 0xF);
        let mut val = 0u32;
        for (j, b) in data.iter().skip(i + 1).take(n).enumerate() {
            val |= (*b as u32) << (8 * j);
        }
        i += 1 + n;
        match (btype, tag) {
            (1, 0) => page = val,
            (1, 7) => size = val,
            (1, 8) => rid = val as u8,
            (1, 9) => count = val,
            (1, 10) => stack.push((page, rid, size, count)),
            (1, 11) => {
                if let Some(s) = stack.pop() {
                    (page, rid, size, count) = s;
                }
            }
            (0, 8) | (0, 9) | (0, 11) => {
                let kind = match tag { 8 => Kind::Input, 9 => Kind::Output, _ => Kind::Feature };
                match out.iter_mut().find(|e| e.0 == kind && e.1 == rid && e.2 == page) {
                    Some(e) => e.3 += size * count,
                    None => out.push((kind, rid, page, size * count)),
                }
            }
            _ => {}
        }
    }
    out.into_iter()
        .map(|(kind, report_id, usage_page, bits)| ReportInfo { kind, report_id, usage_page, size: bits.div_ceil(8) as usize })
        .collect()
}

/// First vendor-defined (usage page >= 0xFF00) report big enough for commands.
pub fn vendor_report(reports: &[ReportInfo]) -> Option<ReportInfo> {
    [Kind::Feature, Kind::Output].iter().find_map(|k| {
        reports.iter().copied().find(|r| r.kind == *k && r.usage_page >= 0xFF00 && r.size >= 32)
    })
}

pub fn hex(d: &[u8]) -> String {
    d.iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(unix)]
fn unhex(s: &str) -> Vec<u8> {
    (0..s.len() / 2).filter_map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).ok()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn real_royuan_descriptor() {
        let d = [0x06, 0xff, 0xff, 0x09, 0x02, 0xa1, 0x01, 0x09, 0x02, 0x15, 0x80, 0x25, 0x7f, 0x95, 0x40, 0x75, 0x08, 0xb1, 0x02, 0xc0];
        let r = vendor_report(&parse_descriptor(&d)).unwrap();
        assert_eq!((r.kind, r.report_id, r.usage_page, r.size), (Kind::Feature, 0, 0xFFFF, 64));
    }

    #[test]
    fn evision_descriptor() {
        let d = [0x06, 0x1C, 0xFF, 0x09, 0x92, 0xA1, 0x01, 0x85, 0x04, 0x09, 0x00, 0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x3F, 0x91, 0x00, 0x09, 0x00, 0x81, 0x00, 0xC0];
        let r = vendor_report(&parse_descriptor(&d)).unwrap();
        assert_eq!((r.kind, r.report_id, r.size), (Kind::Output, 4, 63));
    }
}
