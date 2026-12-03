using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Accessibility;

// MSAA as exposed by the application. Some WinForms controls use simple child IDs.
public static class AccessibleControls {
    [DllImport("oleacc.dll")]
    private static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint id, ref Guid iid,
                                                          [MarshalAs(UnmanagedType.Interface)] out IAccessible obj);
    [DllImport("oleacc.dll")]
    private static extern int AccessibleChildren(IAccessible obj, int start, int count,
        [Out, MarshalAs(UnmanagedType.LPArray, SizeParamIndex=2)] object[] children, out int found);
    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);

    public class Entry {
        public long WindowHandle;
        public string ChildPath;
        public string Name;
        public int Role;
        public string DefaultAction;
        public bool Enabled;
    }

    private static IAccessible Root(IntPtr hwnd, int pid) {
        int owner;
        GetWindowThreadProcessId(hwnd, out owner);
        if (owner != pid) return null;
        var iid = typeof(IAccessible).GUID;
        IAccessible obj;
        return AccessibleObjectFromWindow(hwnd, 0xFFFFFFFC, ref iid, out obj) == 0 ? obj : null;
    }

    private static object[] Children(IAccessible parent) {
        int count = parent.accChildCount;
        if (count > 8192) throw new InvalidOperationException("MSAA child limit reached");
        if (count <= 0) return new object[0];
        object[] buffer = new object[count];
        int found;
        int result = AccessibleChildren(parent, 0, count, buffer, out found);
        if (result < 0) Marshal.ThrowExceptionForHR(result);
        Array.Resize(ref buffer, found);
        return buffer;
    }

    private static void Walk(IAccessible node, int id, long hwnd, string path, int depth,
                             List<Entry> result, ref int visited) {
        if (++visited > 50000 || depth > 64) throw new InvalidOperationException("MSAA traversal limit reached");
        int state;
        try { state = Convert.ToInt32(node.get_accState(id)); }
        catch (COMException) { return; }
        if ((state & 0x20000000) != 0) return; // STATE_SYSTEM_PROTECTED
        string name = node.get_accName(id);
        if (!String.IsNullOrWhiteSpace(name)) {
            string action = null;
            try { action = node.get_accDefaultAction(id); } catch (COMException) {}
            result.Add(new Entry {WindowHandle=hwnd, ChildPath=path, Name=name,
                Role=Convert.ToInt32(node.get_accRole(id)), DefaultAction=action, Enabled=(state & 1)==0});
        }
        if (id != 0) return;
        object[] children = Children(node);
        for (int i=0; i<children.Length; i++) {
            object child = children[i];
            if (child == null) continue;
            IAccessible next = child as IAccessible;
            try {
                if (next != null) Walk(next, 0, hwnd, path+"/"+i, depth+1, result, ref visited);
                else if (child is int && (int)child != 0)
                    Walk(node, (int)child, hwnd, path+"/"+i, depth+1, result, ref visited);
            } catch (COMException) { /* Provider no longer exposes this child. */ }
        }
    }

    public static List<Entry> List(IntPtr top, int pid) {
        var result = new List<Entry>();
        int visited = 0;
        var root = Root(top, pid);
        if (root == null) throw new InvalidOperationException("Main window is inaccessible");
        Walk(root, 0, top.ToInt64(), "", 0, result, ref visited);
        return result;
    }

    public static void Invoke(int pid, long handle, string path, string expectedName, int expectedRole) {
        IAccessible node = Root(new IntPtr(handle), pid);
        if (node == null) throw new InvalidOperationException("Control no longer belongs to this process");
        int id = 0;
        foreach (var part in path.Split(new char[]{'/'}, StringSplitOptions.RemoveEmptyEntries)) {
            if (id != 0) throw new InvalidOperationException("Child path changed");
            object child = Children(node)[Int32.Parse(part)];
            if (child is int) id = (int)child;
            else node = (IAccessible)child;
        }
        int state = Convert.ToInt32(node.get_accState(id));
        if ((state & 0x20000001) != 0 || node.get_accName(id) != expectedName ||
            Convert.ToInt32(node.get_accRole(id)) != expectedRole ||
            String.IsNullOrEmpty(node.get_accDefaultAction(id)))
            throw new InvalidOperationException("Control changed or has no available default action");
        node.accDoDefaultAction(id);
    }
}
