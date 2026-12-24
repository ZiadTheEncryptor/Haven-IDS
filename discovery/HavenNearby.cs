using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Net;
using System.Net.Sockets;
using System.Net.NetworkInformation;
using System.Collections.Generic;
using System.Threading;
using System.Web.Script.Serialization;

// Local DNS-SD browsing limited to the supported home services.
class HavenNearby {
    static readonly string root=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"..",".nearby"));
    static readonly Dictionary<string,DateTime> seen=new Dictionary<string,DateTime>();
    static readonly JavaScriptSerializer json=new JavaScriptSerializer();
    static readonly IPAddress group=IPAddress.Parse("224.0.0.251");
    static void Receive(byte[] packet, IPAddress from, List<UnicastIPAddressInformation> adapters) {
        if(packet.Length<12 || packet.Length>9000 || (packet[2]&128)==0) return;
        byte[] ip=from.GetAddressBytes();
        bool local=false;
        foreach(var a in adapters){
            byte[] own=a.Address.GetAddressBytes(), mask=a.IPv4Mask.GetAddressBytes();
            bool same=true;
            for(int i=0;i<4;i++) if((own[i]&mask[i])!=(ip[i]&mask[i])) same=false;
            if(same && !a.Address.Equals(from))local=true;
        }
        if(!local)return;
        string text=Encoding.ASCII.GetString(packet).ToLowerInvariant();
        string mode=null;
        if(text.Contains("\u0007_shelly") || (text.Contains("shellyplus") && text.Contains("\u0005_http"))) mode="Shelly";
        else if(text.Contains("\u000f_home-assistant"))mode="Home Assistant";
        else if(text.Contains("\u0005_mqtt") || text.Contains("\u0006_mqtts"))mode="MQTT";
        if(mode!=null) seen[mode+"|"+from]=DateTime.UtcNow;
    }
    static DateTime lastBrowse=DateTime.MinValue;
    static readonly AutoResetEvent routerRefresh=new AutoResetEvent(false);
    static void Browse(UdpClient socket,List<UnicastIPAddressInformation> adapters){
        string signal=Path.Combine(root,"requests","browse");
        if((DateTime.UtcNow-lastBrowse).TotalSeconds<8 || !File.Exists(signal))return;
        File.Delete(signal);
        routerRefresh.Set();
        lastBrowse=DateTime.UtcNow;
        foreach(var a in adapters){
            socket.Client.SetSocketOption(SocketOptionLevel.IP,SocketOptionName.MulticastInterface,a.Address.GetAddressBytes());
            foreach(string service in new[]{"_shelly","_home-assistant","_mqtt","_mqtts"}){
                var question=new List<byte>{0,0,0,0,0,1,0,0,0,0,0,0};
                foreach(string label in new[]{service,"_tcp","local"}){
                    question.Add((byte)label.Length);
                    question.AddRange(Encoding.ASCII.GetBytes(label));
                }
                question.AddRange(new byte[]{0,0,12,0,1});
                try{socket.Send(question.ToArray(),question.Count,new IPEndPoint(group,5353));}
                catch(SocketException){}
            }
        }
    }
    static void Save(){
        var entries=new List<object>();
        foreach(var k in new List<string>(seen.Keys)){
            if((DateTime.UtcNow-seen[k]).TotalMinutes>5){seen.Remove(k);continue;}
            var parts=k.Split('|');
            entries.Add(new {mode=parts[0],host=parts[1]});
            if(entries.Count>=64)break;
        }
        string file=Path.Combine(root,"devices.json");
        File.WriteAllText(file+".tmp",json.Serialize(entries));
        if(File.Exists(file))File.Replace(file+".tmp",file,null);else File.Move(file+".tmp",file);
    }
    // Read only the currently associated AP from the Windows WLAN cache.
    // No active WLAN scans. No SSID, BSSID or serial number leaves this method.
    [DllImport("wlanapi.dll")] static extern uint WlanOpenHandle(uint v,IntPtr r,out uint n,out IntPtr h);
    [DllImport("wlanapi.dll")] static extern uint WlanCloseHandle(IntPtr h,IntPtr r);
    [DllImport("wlanapi.dll")] static extern void WlanFreeMemory(IntPtr p);
    [DllImport("wlanapi.dll")] static extern uint WlanQueryInterface(IntPtr h,ref Guid id,int op,IntPtr r,out int size,out IntPtr data,IntPtr type);
    [DllImport("wlanapi.dll")] static extern uint WlanGetNetworkBssList(IntPtr h,ref Guid id,IntPtr ssid,int type,bool secure,IntPtr r,out IntPtr data);
    [DllImport("iphlpapi.dll")] static extern uint GetBestInterface(uint dest,out uint index);
    static string WpsModel(byte[] data){
        var fields=new SortedDictionary<int,string>();
        for(int i=0;i+2<=data.Length;){
            int type=data[i++],end=i+1+data[i];
            i++;
            if(end>data.Length)break;
            if(type==221 && end-i>=4 && data[i]==0 && data[i+1]==80 && data[i+2]==242 && data[i+3]==4){
                for(int j=i+4;j+4<=end;){
                    int tag=data[j]*256+data[j+1],len=data[j+2]*256+data[j+3];
                    j+=4;
                    if(j+len>end)break;
                    if((tag==0x1021||tag==0x1023||tag==0x1024)&&len>0&&len<=64){
                        string value=Encoding.UTF8.GetString(data,j,len).Trim(' ','\0');
                        if(System.Text.RegularExpressions.Regex.IsMatch(value,@"^[a-zA-Z0-9 ._()+/-]+$")&&!fields.ContainsValue(value))
                            fields[tag]=value;
                    }
                    j+=len;
                }
            }
            i=end;
        }
        return String.Join(" ",fields.Values);
    }
    static string AccessPoint(Guid id){
        IntPtr h=IntPtr.Zero,c=IntPtr.Zero,b=IntPtr.Zero,z=IntPtr.Zero;
        try{
            uint v;int size;
            if(WlanOpenHandle(2,z,out v,out h)!=0||WlanQueryInterface(h,ref id,7,z,out size,out c,z)!=0||size<566)return "";
            if(WlanGetNetworkBssList(h,ref id,z,3,false,z,out b)!=0)return "";
            // Native WLAN_CONNECTION_ATTRIBUTES and WLAN_BSS_ENTRY (Windows x64).
            int total=Marshal.ReadInt32(b),count=Marshal.ReadInt32(b,4);
            if(total<8||count<1||count>(total-8)/360)return "";
            for(int k=0;k<count;k++){
                int pos=8+k*360;
                bool match=true;
                for(int j=0;j<6;j++)if(Marshal.ReadByte(c,560+j)!=Marshal.ReadByte(b,pos+40+j))match=false;
                if(!match)continue;
                int offset=Marshal.ReadInt32(b,pos+352),len=Marshal.ReadInt32(b,pos+356);
                if(offset<360||len<1||len>65536||offset>total-pos-len)return "";
                byte[] bytes=new byte[len];
                Marshal.Copy(IntPtr.Add(b,pos+offset),bytes,0,len);
                return WpsModel(bytes);
            }
        }catch(Exception){ /* WLAN metadata or location permission unavailable. */ }
        finally{
            if(b!=z)WlanFreeMemory(b);
            if(c!=z)WlanFreeMemory(c);
            if(h!=z)WlanCloseHandle(h,z);
        }
        return "";
    }
    // Use the Windows Internet Gateway discovery service. Never request credentials.
    static void RouterLoop(){
        while(true){
            try{
                string ap="",medium="";
                uint best;
                bool routed=GetBestInterface(0x01010101,out best)==0;
                var gateways=new HashSet<string>();
                foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()){
                    if(nic.OperationalStatus!=OperationalStatus.Up ||
                       (nic.NetworkInterfaceType!=NetworkInterfaceType.Wireless80211 &&
                        nic.NetworkInterfaceType!=NetworkInterfaceType.Ethernet))continue;
                    var props=nic.GetIPProperties().GetIPv4Properties();
                    if(props==null||!routed||props.Index!=best)continue;
                    medium=nic.NetworkInterfaceType==NetworkInterfaceType.Wireless80211?"Wi-Fi":"Ethernet";
                    Guid id;
                    if(medium=="Wi-Fi"&&Guid.TryParse(nic.Id,out id))ap=AccessPoint(id);
                    foreach(var gateway in nic.GetIPProperties().GatewayAddresses)
                        if(gateway.Address.AddressFamily==AddressFamily.InterNetwork)
                            gateways.Add(gateway.Address.ToString());
                }
                string model="";
                if(gateways.Count>0)try{
                    dynamic finder=Activator.CreateInstance(Type.GetTypeFromProgID("UPnP.UPnPDeviceFinder"));
                    foreach(dynamic item in finder.FindByType("urn:schemas-upnp-org:device:InternetGatewayDevice:1",0)){
                        Uri page;
                        if(!Uri.TryCreate((string)item.PresentationURL,UriKind.Absolute,out page) ||
                           !gateways.Contains(page.Host))continue;
                        model=String.Join(" ",new string[]{item.ManufacturerName,item.ModelName,item.ModelNumber}).Trim();
                        if(model.Length>0)break;
                    }
                }
                catch(Exception){ /* Keep route and AP information without UPnP. */ }
                string path=Path.Combine(root,"router.json");
                string data=new JavaScriptSerializer().Serialize(new {connected=gateways.Count>0,model=model,ap=ap,medium=medium});
                File.WriteAllText(path+".tmp",data);
                if(File.Exists(path))File.Replace(path+".tmp",path,null);else File.Move(path+".tmp",path);
            }catch(Exception){ /* Expire old results if the Windows service is unavailable. */ }
            routerRefresh.WaitOne(60000);
        }
    }
    static void Main(){
        bool first;
        using(var mutex=new Mutex(true,"Local\\HavenWifiAnnouncements",out first)){
            if(!first)return;
            Directory.CreateDirectory(root);
            Directory.CreateDirectory(Path.Combine(root,"requests"));
            NetworkChange.NetworkAddressChanged+=delegate{routerRefresh.Set();};
            new Thread(RouterLoop){IsBackground=true}.Start();
            string previous="";
            while(true){
                try{
                    var adapters=new List<UnicastIPAddressInformation>();
                    using(var socket=new UdpClient(AddressFamily.InterNetwork)){
                        socket.ExclusiveAddressUse=false;
                        socket.Client.SetSocketOption(SocketOptionLevel.Socket,SocketOptionName.ReuseAddress,true);
                        socket.Client.Bind(new IPEndPoint(IPAddress.Any,5353));
                        socket.Client.ReceiveTimeout=2000;
                        foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()){
                            if(nic.NetworkInterfaceType!=NetworkInterfaceType.Wireless80211 || nic.OperationalStatus!=OperationalStatus.Up)continue;
                            foreach(var a in nic.GetIPProperties().UnicastAddresses){
                                if(a.Address.AddressFamily!=AddressFamily.InterNetwork)continue;
                                socket.JoinMulticastGroup(group,a.Address);
                                adapters.Add(a);
                            }
                        }
                        string current=String.Join(",",adapters.ConvertAll(a=>a.Address.ToString()));
                        if(current!=previous){seen.Clear();previous=current;}
                        Save();
                        var end=DateTime.UtcNow.AddMinutes(1);
                        var next=DateTime.UtcNow.AddSeconds(5);
                        while(DateTime.UtcNow<end){
                            Browse(socket,adapters);
                            IPEndPoint from=null;
                            try{var data=socket.Receive(ref from);Receive(data,from.Address,adapters);}
                            catch(SocketException e){if(e.SocketErrorCode!=SocketError.TimedOut)throw;}
                            if(DateTime.UtcNow>=next){Save();next=DateTime.UtcNow.AddSeconds(5);}
                        }
                    }
                }catch(Exception){Thread.Sleep(10000);}
            }
        }
    }
}
