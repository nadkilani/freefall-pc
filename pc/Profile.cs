// Saved settings (settings.dat, protected with DPAPI for the current user).
// A feature adds its own fields in its own file:
//     partial class Desktop { public partial class Profile { public bool MyFeature; } }
// Use public fields with a default. Loading tolerates missing and unknown
// fields: an older settings.dat keeps the defaults, and JavaScriptSerializer
// skips keys it has no field for.
partial class Desktop {
    public partial class Profile {
        public int Vendor, Shortcut;
        public string Instructions="";
        public bool Speak, Marks=true;
        public string[] Models=(string[])Desktop.Models.Clone(), Keys=new string[Vendors.Length];
    }
}
