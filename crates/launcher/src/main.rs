//! Windows release launcher. The packager appends a ZIP to the linked binary.
//! The build fixes both its size and SHA-256 so unverified archives are never run.
#![cfg_attr(windows, windows_subsystem = "windows")]

use sha2::{Digest, Sha256};
use std::error::Error;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::process::Command;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn unpack(mut input: File, length: u64, digest: &str, parent: &Path) -> Result<PathBuf> {
    let start = input
        .metadata()?
        .len()
        .checked_sub(length)
        .ok_or("Incomplete download")?;
    input.seek(SeekFrom::Start(start))?;
    let mut hash = Sha256::new();
    io::copy(&mut input.by_ref().take(length), &mut hash)?;
    if format!("{:x}", hash.finalize()) != digest {
        return Err("Damaged application. Download a fresh copy from GitHub Releases.".into());
    }
    fs::create_dir_all(parent)?;
    let staging = tempfile::tempdir_in(parent)?;
    input.rewind()?;
    zip::ZipArchive::new(input)?.extract(staging.path())?;
    let dest = parent.join(&digest[..16]);
    // Publish only a complete directory. Simultaneous launches can race here.
    if let Err(error) = fs::rename(staging.path(), &dest)
        && !dest.is_dir()
    {
        return Err(error.into());
    }
    Ok(dest)
}

fn run() -> Result<()> {
    let digest = option_env!("OD_PAYLOAD_SHA256")
        .ok_or("Use maintenance/package.py to build the Windows executable.")?;
    let length = option_env!("OD_PAYLOAD_SIZE")
        .ok_or("Missing bundle size")?
        .parse()?;
    let check = std::env::args_os().nth(1).as_deref() == Some(std::ffi::OsStr::new("--self-test"));
    let scratch = if check {
        Some(tempfile::tempdir()?)
    } else {
        None
    };
    let parent = match &scratch {
        Some(dir) => dir.path().to_owned(),
        None => PathBuf::from(std::env::var_os("LOCALAPPDATA").ok_or("Missing LocalAppData")?)
            .join("OpenDownloader")
            .join("versions"),
    };
    let root = parent.join(&digest[..16]);
    if !root.is_dir() {
        unpack(
            File::open(std::env::current_exe()?)?,
            length,
            digest,
            &parent,
        )?;
    }
    let mut app = Command::new(root.join("runtime/pythonw.exe"));
    app.current_dir(&root).args(["-I", "-B", "portable.py"]);
    if check {
        if !app.arg("--self-test").status()?.success() {
            return Err("Bundled runtime check failed".into());
        }
    } else {
        app.spawn()?;
    }
    Ok(())
}

fn main() {
    if let Err(err) = run() {
        eprintln!("Open Downloader: {err}");
        #[cfg(windows)]
        if !std::env::args_os().any(|arg| arg == "--self-test") {
            use windows_sys::Win32::UI::WindowsAndMessaging::{MB_ICONERROR, MessageBoxW};
            let message: Vec<_> = err.to_string().encode_utf16().chain([0]).collect();
            // SAFETY: both strings are NUL terminated and outlive this synchronous call.
            unsafe {
                MessageBoxW(
                    std::ptr::null_mut(),
                    message.as_ptr(),
                    windows_sys::w!("Open Downloader"),
                    MB_ICONERROR,
                );
            }
        }
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use zip::write::SimpleFileOptions;

    #[test]
    fn only_publish_verified_payload_and_tolerate_duplicate_launches() {
        let mut payload = zip::ZipWriter::new(io::Cursor::new(Vec::new()));
        payload
            .start_file("runtime/sample.txt", SimpleFileOptions::default())
            .unwrap();
        payload.write_all(b"test").unwrap();
        let bytes = payload.finish().unwrap().into_inner();
        let hash = format!("{:x}", Sha256::digest(&bytes));
        let parent = tempfile::tempdir().unwrap();
        let input = parent.path().join("package.exe");
        fs::write(
            &input,
            [b"fake executable header".as_slice(), &bytes].concat(),
        )
        .unwrap();
        let extract = |size| unpack(File::open(&input).unwrap(), size, &hash, parent.path());
        let length = bytes.len() as u64;
        assert!(extract(length - 1).is_err());
        assert!(!parent.path().join(&hash[..16]).exists());
        let dest = extract(length).unwrap();
        assert_eq!(fs::read(dest.join("runtime/sample.txt")).unwrap(), b"test");
        assert_eq!(extract(length).unwrap(), dest);
    }
}
