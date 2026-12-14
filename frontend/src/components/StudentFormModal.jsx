import { useEffect, useId, useRef, useState } from "react";
import Modal from "./Modal";
import useLiveData from "../hooks/useLiveData";
import { ErrorState, Icon } from "./UI";
import { STUDENT_API, sendForm } from "../api";

// Existing school names used across the records, offered as suggestions.
const SCHOOLS = [
  "School of Arts and Sciences", "School of Business and Accountancy", "School of Computing",
  "School of Education", "School of Engineering and Architecture", "School of Hospitality and Tourism Management",
  "School of Nursing and Allied Medical Sciences", "College of Criminal Justice Education and Forensics",
];
const OPTIONAL = [["department", "Department", 150], ["course", "Course / Program", 150], ["year_level", "Year level", 40],
  ["student_status", "Student status", 50], ["date_registered", "Date registered"]];
const FIELDS = [["student_number", "Student ID number"], ["full_name", "Full name"], ["email", "Email"], ["college", "School"], ["barcode", "Barcode number"], ...OPTIONAL];

// student = null adds a new student; otherwise edits that student's information.
export default function StudentFormModal({ student = null, schools = [], onClose, onSaved }) {
  const ids = { portrait: useId(), photo: useId(), list: useId(), ...Object.fromEntries(FIELDS.map(([name]) => [name, `student-form-${name}`])) };
  const setting = useLiveData(`${STUDENT_API}settings/barcode/`);
  const barcodeEnabled = setting.data ? setting.data.barcode_enabled : !student?.barcode_hidden;
  const [values, setValues] = useState(() => Object.fromEntries(FIELDS.map(([name]) => [name, student?.[name] ?? ""])));
  const [portrait, setPortrait] = useState(null);
  const [photo, setPhoto] = useState(null);
  const [backPhoto, setBackPhoto] = useState(null);
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const pending = useRef(false);
  const previewUrl = useRef("");
  useEffect(() => () => { if (previewUrl.current) URL.revokeObjectURL(previewUrl.current); }, []);
  function choosePhoto(event) {
    const file = event.target.files?.[0] || null;
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current);
    previewUrl.current = file ? URL.createObjectURL(file) : "";
    setPhoto(file);
    setPreview(previewUrl.current);
  }
  const update = name => event => setValues(previous => ({ ...previous, [name]: name === "barcode" ? event.target.value.replace(/\D/g, "") : event.target.value }));

  async function submit(event) {
    event?.preventDefault();
    if (pending.current) return;
    const missing = FIELDS.slice(0, 4).find(([name]) => !String(values[name]).trim());
    if (missing) { setError({ message: `${missing[1]} is required.`, field: missing[0] }); return; }
    const form = new FormData();
    for (const [name] of FIELDS) {
      if (name === "barcode" && !barcodeEnabled) continue;   // Never send (or clear) a hidden barcode.
      if (student && String(values[name] ?? "") === String(student[name] ?? "")) continue;   // Only changed fields.
      if (!student && name === "date_registered" && !values[name]) continue;
      form.append(name, String(values[name]).trim());
    }
    if (portrait) form.append("profile_picture", portrait);
    if (photo) form.append("id_front", photo);
    if (backPhoto) form.append("id_back", backPhoto);
    if (student && ![...form.keys()].length) { onClose(); return; }
    pending.current = true; setBusy(true); setError(null);
    try {
      const saved = await sendForm(student ? `${STUDENT_API}${student.id}/` : STUDENT_API, student ? "PATCH" : "POST", form);
      onSaved?.(saved);
      onClose();
    } catch (failure) {
      setError({ message: failure.message, field: failure.field });
      document.getElementById(ids[failure.field])?.focus();
    } finally {
      pending.current = false; setBusy(false);
    }
  }

  const invalid = name => error?.field === name ? "is-invalid" : "";
  const schoolOptions = [...new Set([...SCHOOLS, ...schools.filter(Boolean)])].sort();
  return <Modal id="student-form-modal" large title={student ? "Edit student information" : "Add student"} busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-primary" disabled={busy} onClick={submit}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="check2" />{student ? "Save changes" : "Add student"}</>}</button>
  </>}><form onSubmit={submit} noValidate>
    <div className="row g-3">
      <div className="col-md-6"><label className="form-label" htmlFor={ids.student_number}>Student ID number *</label><input id={ids.student_number} className={`form-control ${invalid("student_number")}`} value={values.student_number} onChange={update("student_number")} maxLength={20} autoComplete="off" required /></div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.full_name}>Full name *</label><input id={ids.full_name} className={`form-control ${invalid("full_name")}`} value={values.full_name} onChange={update("full_name")} maxLength={150} placeholder="Surname, First Name M." required /></div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.email}>Email *</label><input id={ids.email} type="email" className={`form-control ${invalid("email")}`} value={values.email} onChange={update("email")} maxLength={254} required /><div className="form-text">Violation notices are sent to this address.</div></div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.college}>School *</label><input id={ids.college} className={`form-control ${invalid("college")}`} value={values.college} onChange={update("college")} list={ids.list} maxLength={150} required /><datalist id={ids.list}>{schoolOptions.map(name => <option key={name} value={name} />)}</datalist></div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.barcode}>Barcode number</label>
        {barcodeEnabled
          ? <><input id={ids.barcode} inputMode="numeric" className={`form-control ${invalid("barcode")}`} value={values.barcode} onChange={update("barcode")} maxLength={50} autoComplete="off" placeholder="Digits printed under the ID barcode" /><div className="form-text">Digits only. Leave empty if the student has no barcode yet.</div></>
          : <><input id={ids.barcode} className="form-control" value="Hidden (student ID barcodes are disabled)" disabled /><div className="form-text">Turn on "Allow Student ID Barcode" in System Settings to view or change it.</div></>}
      </div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.photo}>ID photo (optional)</label><input id={ids.photo} type="file" accept="image/*" className={`form-control ${invalid("id_front")}`} onChange={choosePhoto} /><div className="form-text">{student?.id_front ? "Choose a file only to replace the current photo." : "Used if no profile picture is available. Up to 5 MB."}</div>
        {(preview || student?.id_front) && <img src={preview || student.id_front} alt="ID photo preview" className="mt-2 rounded border" style={{ maxHeight: 120, maxWidth: "100%" }} />}</div>
      {OPTIONAL.map(([name, label, limit]) => <div key={name} className="col-md-6">
        <label className="form-label" htmlFor={ids[name]}>{label}</label>
        <input id={ids[name]} className={`form-control ${invalid(name)}`} value={values[name]}
          onChange={update(name)} maxLength={limit} type={name === "date_registered" ? "date" : "text"} />
      </div>)}
      <div className="col-md-6"><label className="form-label" htmlFor="student-form-id-back">ID back (optional)</label>
        <input id="student-form-id-back" type="file" accept="image/*" className={`form-control ${invalid("id_back")}`} onChange={event => setBackPhoto(event.target.files?.[0] || null)} />
        <div className="form-text">{student?.id_back ? "Choose a file only to replace the current image." : "Back of the student ID card. Up to 5 MB."}</div>
        {student?.id_back && !backPhoto && <img src={student.id_back} alt="Current ID back" className="mt-2 rounded border" style={{ maxHeight: 120, maxWidth: "100%" }} />}</div>
      <div className="col-md-6"><label className="form-label" htmlFor={ids.portrait}>Profile picture (optional)</label>
        <input id={ids.portrait} type="file" accept="image/*" className={`form-control ${invalid("profile_picture")}`}
          onChange={event => setPortrait(event.target.files?.[0] || null)} />
        {student?.profile_picture && !portrait && <img src={student.profile_picture} alt="Current portrait" height="80" className="mt-2 rounded" />}
      </div>
    </div>
    <ErrorState error={error?.message} />
  </form></Modal>;
}
