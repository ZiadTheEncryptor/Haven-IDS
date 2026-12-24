using System;
using System.IO;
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
    static void Browse(UdpClient socket,List<UnicastIPAddressInformation> adapters){
        string signal=Path.Combine(root,"requests","browse");
        if((DateTime.UtcNow-lastBrowse).TotalSeconds<8 || !File.Exists(signal))return;
        File.Delete(signal);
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
    // Use the Windows Internet Gateway discovery service. Never request credentials.
    static void RouterLoop(){
        while(true){
            try{
                var gateways=new HashSet<string>();
                foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()){
                    if(nic.OperationalStatus!=OperationalStatus.Up ||
                       nic.NetworkInterfaceType!=NetworkInterfaceType.Wireless80211)continue;
                    foreach(var gateway in nic.GetIPProperties().GatewayAddresses)
                        if(gateway.Address.AddressFamily==AddressFamily.InterNetwork)
                            gateways.Add(gateway.Address.ToString());
                }
                string model="";
                if(gateways.Count>0){
                    dynamic finder=Activator.CreateInstance(Type.GetTypeFromProgID("UPnP.UPnPDeviceFinder"));
                    foreach(dynamic item in finder.FindByType("urn:schemas-upnp-org:device:InternetGatewayDevice:1",0)){
                        Uri page;
                        if(!Uri.TryCreate((string)item.PresentationURL,UriKind.Absolute,out page) ||
                           !gateways.Contains(page.Host))continue;
                        model=String.Join(" ",new string[]{item.ManufacturerName,item.ModelName,item.ModelNumber}).Trim();
                        if(model.Length>0)break;
                    }
                }
                string path=Path.Combine(root,"router.json");
                string data=new JavaScriptSerializer().Serialize(new {connected=gateways.Count>0,model=model,gateways=new List<string>(gateways)});
                File.WriteAllText(path+".tmp",data);
                if(File.Exists(path))File.Replace(path+".tmp",path,null);else File.Move(path+".tmp",path);
            }catch(Exception){ /* Expire old results if the Windows service is unavailable. */ }
            Thread.Sleep(60000);
        }
    }
    static void Main(){
        bool first;
        using(var mutex=new Mutex(true,"Local\\HavenWifiAnnouncements",out first)){
            if(!first)return;
            Directory.CreateDirectory(root);
            Directory.CreateDirectory(Path.Combine(root,"requests"));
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
