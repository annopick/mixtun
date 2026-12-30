// Loaded by Windows PowerShell 5.1 Add-Type. No external assemblies.
using System;
using System.ComponentModel;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;

// Start suspended so even a failed job assignment cannot leave a running TUN.
// The job handle is private to the dedicated powershell.exe process.
public sealed class SmokeCore : IDisposable {
    [StructLayout(LayoutKind.Sequential)]
    struct Startup {
        public int size;
        public IntPtr reserved, desktop, title;
        public int x,y,w,h,cols,rows,fill,flags;
        public short show, reservedSize;
        public IntPtr reservedData, input, output, error;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Child {
        public IntPtr process, thread;
        public uint pid, tid;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct Limits {
        public long processTime, jobTime;
        public uint flags;
        public UIntPtr minSet, maxSet;
        public uint maxProcesses;
        public UIntPtr affinity;
        public uint priority, scheduling;
        public ulong reads, writes, other, readBytes, writeBytes, otherBytes;
        public UIntPtr processMemory, jobMemory, processPeak, jobPeak;
    }
    const string K = "kernel32.dll";
    [DllImport(K, SetLastError=true)] static extern IntPtr CreateJobObject(IntPtr attrs, string name);
    [DllImport(K, SetLastError=true)] static extern bool SetInformationJobObject(IntPtr job, int kind, ref Limits limits, int size);
    [DllImport(K, SetLastError=true, CharSet=CharSet.Unicode)] static extern bool CreateProcess(string exe, StringBuilder args, IntPtr pa, IntPtr ta, bool inherit, uint flags, IntPtr env, string cwd, ref Startup startup, out Child info);
    [DllImport(K, SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport(K, SetLastError=true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport(K)] static extern bool GenerateConsoleCtrlEvent(uint signal, uint group);
    [DllImport(K)] static extern bool TerminateProcess(IntPtr process, uint code);
    [DllImport(K, SetLastError = true)] static extern bool GetExitCodeProcess(IntPtr process, out uint code);
    [DllImport(K)] static extern uint WaitForSingleObject(IntPtr handle, uint ms);
    [DllImport(K)] static extern bool CloseHandle(IntPtr handle);

    IntPtr job;
    Child child;
    public uint Pid { get { return child.pid; } }
    public bool Running { get { return WaitForSingleObject(child.process, 0) == 258; } }
    public bool Forced { get; private set; }
    public bool RunningAtStop { get; private set; }
    public bool ControlBreakSent { get; private set; }
    public uint ExitCode { get; private set; }

    public SmokeCore(string exe, string config) {
        job = CreateJobObject(IntPtr.Zero, null);
        if (job == IntPtr.Zero) throw new Win32Exception();
        try {
            var limits = new Limits { flags = 0x2000 }; // KILL_ON_JOB_CLOSE
            if (!SetInformationJobObject(job, 9, ref limits, Marshal.SizeOf(limits))) throw new Win32Exception();
            var startup = new Startup();
            startup.size = Marshal.SizeOf(startup);
            var args = new StringBuilder("\"" + exe + "\" run -c \"" + config + "\"");
            // CREATE_NEW_PROCESS_GROUP | CREATE_SUSPENDED
            if (!CreateProcess(exe,args,IntPtr.Zero,IntPtr.Zero,false,0x204,IntPtr.Zero,
                               Path.GetDirectoryName(exe),ref startup,out child)) throw new Win32Exception();
            if (!AssignProcessToJobObject(job, child.process) || ResumeThread(child.thread) == uint.MaxValue) {
                var error = new Win32Exception();
                TerminateProcess(child.process, 1);
                throw error;
            }
        } catch {
            CloseHandle(job);
            if (child.process != IntPtr.Zero) CloseHandle(child.process);
            throw;
        } finally {
            if (child.thread != IntPtr.Zero) CloseHandle(child.thread);
        }
    }
    public void Dispose() {
        if (job == IntPtr.Zero) return;
        // CTRL_BREAK only for this group, never broadcast. SSH may lack a console.
        RunningAtStop = Running;
        ControlBreakSent = RunningAtStop && child.pid != 0 && GenerateConsoleCtrlEvent(1, child.pid);
        if (ControlBreakSent)
            WaitForSingleObject(child.process, 5000);
        Forced = Running;
        CloseHandle(job);
        job = IntPtr.Zero;
        uint result = WaitForSingleObject(child.process, 5000);
        uint code = 0;
        bool gotExitCode = result == 0 && GetExitCodeProcess(child.process, out code);
        CloseHandle(child.process);
        if (!gotExitCode) throw new Exception("Core exit unconfirmed");
        ExitCode = code;
    }
}

// Sequential client and target. The request is small enough to send before
// accepting it. Every read, connect and accept has a deadline.
public sealed class SmokeTarget : IDisposable {
    readonly UdpClient dns = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
    readonly TcpListener echo = new TcpListener(IPAddress.Loopback, 0);
    public int DnsPort { get { return ((IPEndPoint)dns.Client.LocalEndPoint).Port; } }
    public int EchoPort { get { return ((IPEndPoint)echo.LocalEndpoint).Port; } }
    const int Timeout = 5000;
    static readonly Encoding ASCII = Encoding.ASCII;
    public SmokeTarget() {
        dns.Client.ReceiveTimeout = Timeout;
        echo.Start(1);
    }
    public void Dispose() { dns.Close(); echo.Stop(); }

    static void Bind(Socket socket, string source, int index) {
        socket.ReceiveTimeout = socket.SendTimeout = Timeout;
        if (index > 0) // Windows IP_UNICAST_IF takes a network-order index
            socket.SetSocketOption(SocketOptionLevel.IP, (SocketOptionName)31, IPAddress.HostToNetworkOrder(index));
        socket.Bind(new IPEndPoint(IPAddress.Parse(source), 0));
    }
    static void Connect(TcpClient client, string dest, int port) {
        var task = client.ConnectAsync(IPAddress.Parse(dest), port);
        if (!task.Wait(Timeout)) throw new TimeoutException("TCP connect");
    }
    static byte[] Read(NetworkStream stream, int n) {
        byte[] data = new byte[n];
        for (int offset = 0; offset < n;) {
            int count = stream.Read(data, offset, n - offset);
            if (count == 0) throw new EndOfStreamException();
            offset += count;
        }
        return data;
    }
    static void Check(bool ok) { if (!ok) throw new InvalidDataException("Unexpected smoke payload"); }
    static void Match(byte[] data, int offset, byte[] expected) {
        Check(data.Length >= offset + expected.Length);
        for (int i=0; i<expected.Length; i++) Check(data[offset+i] == expected[i]);
    }
    public string Query(bool tcp, string source, int index, string dest, int port, string label) {
        var question = new MemoryStream();
        foreach (string part in new string[]{label,"m0","test"}) {
            question.WriteByte((byte)part.Length);
            question.Write(ASCII.GetBytes(part),0,part.Length);
        }
        question.Write(new byte[]{0,0,1,0,1},0,5);
        byte[] q = question.ToArray();
        byte[] packet = new byte[12+q.Length];
        packet[0]=0x42; packet[1]=0x17; packet[2]=1; packet[5]=1;
        q.CopyTo(packet,12);
        using (var udp = new UdpClient(AddressFamily.InterNetwork))
        using (var client = new TcpClient(AddressFamily.InterNetwork)) {
            NetworkStream stream = null;
            if (tcp) {
                Bind(client.Client,source,index);
                Connect(client,dest,port);
                stream = client.GetStream();
                stream.WriteByte(0); stream.WriteByte((byte)packet.Length);
                stream.Write(packet,0,packet.Length);
            } else {
                Bind(udp.Client,source,index);
                udp.Connect(IPAddress.Parse(dest),port);
                udp.Send(packet,packet.Length);
            }
            IPEndPoint peer = null;
            byte[] request = dns.Receive(ref peer);
            Check(IPAddress.IsLoopback(peer.Address) && request.Length>=12 && request[4]==0 && request[5]==1);
            string upstream = peer.ToString();
            Match(request,12,q); // upstream can rewrite the ID or append EDNS
            byte[] answer = {192,0,2,250};
            byte[] rr = {192,12,0,1,0,1,0,0,0,1,0,4};
            byte[] reply = new byte[packet.Length+16];
            packet.CopyTo(reply,0);
            reply[0]=request[0]; reply[1]=request[1]; reply[2]=0x81; reply[3]=0x80; reply[7]=1;
            rr.CopyTo(reply,packet.Length);
            answer.CopyTo(reply,packet.Length+12);
            dns.Send(reply,reply.Length,peer);
            byte[] result;
            if (tcp) {
                byte[] length = Read(stream,2);
                result = Read(stream,length[0]*256+length[1]);
            } else result = udp.Receive(ref peer);
            Check(result.Length >= reply.Length && result[0]==packet[0] && result[1]==packet[1]
                && (result[2]&0x82)==0x80 && (result[3]&15)==0 && result[4]==0 && result[5]==1
                && result[6]==0 && result[7]==1);
            Match(result,12,q);
            int pos = packet.Length;
            if (result[pos]==192 && result[pos+1]==12) pos+=2;
            else { for(int i=0;i<q.Length-4;i++) Check(result[pos++]==q[i]); }
            Match(result,pos,new byte[]{0,1,0,1});
            Match(result,pos+8,new byte[]{0,4});
            Match(result,pos+10,answer);
            return "udp/"+DnsPort+" "+upstream+" "+label+".m0.test A 192.0.2.250";
        }
    }
    public string Echo(string source, int index, string dest, int port, string token) {
        using (var client = new TcpClient(AddressFamily.InterNetwork)) {
            Bind(client.Client,source,index);
            Connect(client,dest,port);
            byte[] message = ASCII.GetBytes(token);
            var stream = client.GetStream();
            stream.Write(message,0,message.Length);
            if (!echo.Server.Poll(Timeout*1000, SelectMode.SelectRead)) throw new TimeoutException("Target accept");
            using (var server = echo.AcceptTcpClient()) {
                server.ReceiveTimeout = server.SendTimeout = Timeout;
                var peer = (IPEndPoint)server.Client.RemoteEndPoint;
                Check(IPAddress.IsLoopback(peer.Address));
                var target = server.GetStream();
                byte[] received = Read(target,message.Length);
                Match(received,0,message);
                target.Write(received,0,received.Length);
                Match(Read(stream,message.Length),0,message);
                return "tcp/"+EchoPort+" "+peer+" "+ASCII.GetString(received);
            }
        }
    }
}
