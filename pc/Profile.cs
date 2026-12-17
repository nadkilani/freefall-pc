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
        // The last mode (index in Modes; new installs: Drive) and scope ("" is the whole desktop).
        public int Mode=3;
        public string ScopeIdentity="";
        // Service and scope kinds whose sharing was already shown once (LiveRules.SharedKey).
        public string[] SharedSeen=new string[0];
    }
}
