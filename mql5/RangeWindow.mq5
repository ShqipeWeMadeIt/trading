// Original v0.1 synthetic engineering harness. No terminal trading interface.
#property version "1.00" // compiler metadata; research protocol v0.1
#resource "synthetic.csv" as string Fixture

input bool ReplayEmbedded=true;
input double SpreadMultiplier=1.0;
input double StartingCapital=10000.0;
input double Slippage=0.10;
const double Fee=0.05, Quantity=1.0, StopDistance=2.0, TargetDistance=3.0;
double cash=10000, equity=10000, peakEquity=10000, peakClosed=10000;
double equityDD=0, closedDD=0, highMid, lowMid, lastMid, entry;
datetime day=0, bucket=0, cutoff=0, signalTime=0, entryTime=0;
int side=0;
bool blocked=false, attempted=false;

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION)
      || MQLInfoInteger(MQL_FORWARD)) return INIT_FAILED;
   if(!ReplayEmbedded && (_Symbol!="SYNTH_RANGE_V01" || !SymbolInfoInteger(_Symbol,SYMBOL_CUSTOM)))
      return INIT_FAILED;
   if(!MathIsValidNumber(SpreadMultiplier) || SpreadMultiplier<1
      || !MathIsValidNumber(Slippage) || Slippage<0) return INIT_PARAMETERS_INCORRECT;
   if(!MathIsValidNumber(StartingCapital) || StartingCapital<=0) return INIT_PARAMETERS_INCORRECT;
   cash=equity=peakEquity=peakClosed=StartingCapital;
   return INIT_SUCCEEDED;
}

void Mark(double value)
{
   equity=value;
   double closed=cash+(side==0 ? 0 : Fee);
   peakClosed=MathMax(closed,peakClosed);
   peakEquity=MathMax(value,peakEquity);
   closedDD=MathMax(closedDD,100*(peakClosed-closed)/peakClosed);
   equityDD=MathMax(equityDD,100*(peakEquity-value)/peakEquity);
}

void Close(datetime stamp,double fill,string reason)
{
   double gross=side*(fill-entry)*Quantity;
   cash+=gross-Fee;
   PrintFormat("V01TRADE,%I64d,%I64d,%I64d,%d,%.10f,%.10f,%s,%.10f",
               (long)signalTime,(long)entryTime,(long)stamp,side,entry,fill,reason,gross-2*Fee);
   side=0;
   Mark(cash);
}

bool Observe(datetime stamp,double rawBid,double rawAsk)
{
   double mid=rawBid+(rawAsk-rawBid)/2;
   double half=(rawAsk-rawBid)*SpreadMultiplier/2;
   double bid=mid-half, ask=mid+half;
   if(!MathIsValidNumber(rawBid) || !MathIsValidNumber(rawAsk) || !MathIsValidNumber(bid-Slippage) || !MathIsValidNumber(ask+Slippage)) return false;
   if(rawBid<=0 || rawAsk<rawBid || bid-Slippage<=0) return false;
   datetime today=stamp-stamp%86400;
   if(side!=0)
   {
      double quote=side==1 ? bid : ask;
      double fill=quote-side*Slippage;
      double move=side*(quote-entry);
      if(stamp>=cutoff) Close(stamp,fill,today==cutoff-cutoff%86400 ? "session_end" : "delayed_session_end");
      else if(move<=-StopDistance) Close(stamp,fill,"stop");
      else if(move>=TargetDistance) Close(stamp,entry+side*TargetDistance,"target");
      else Mark(cash+side*(fill-entry)*Quantity-Fee);
   }
   if(today!=day)
   {
      day=today;
      bucket=0;
      blocked=false;
      attempted=false;
      highMid=-DBL_MAX;
      lowMid=DBL_MAX;
   }
   MqlDateTime parts;
   TimeToStruct(stamp,parts);
   datetime start=day+7*3600, end=day+8*3600, finish=day+15*3600;
   if(parts.day_of_week==0 || parts.day_of_week==6 || stamp<start || stamp>=finish) return true;
   datetime current=stamp-stamp%900;
   if((bucket==0 && current!=start) ||
      (bucket!=0 && current!=bucket && current!=bucket+900 && !attempted)) blocked=true;
   if(!blocked && !attempted && side==0 && current==bucket+900 && bucket>=end)
   {
      int direction=lastMid>highMid ? 1 : (lastMid<lowMid ? -1 : 0);
      if(direction!=0)
      {
         attempted=true;
         entry=direction==1 ? ask+Slippage : bid-Slippage;
         if(cash>=entry*Quantity+2*Fee)
         {
            side=direction;
            cutoff=finish;
            signalTime=current;
            entryTime=stamp;
            cash-=Fee;
            double quote=side==1 ? bid : ask;
            double fill=quote-side*Slippage;
            Mark(cash+side*(fill-entry)*Quantity-Fee);
            if(side*(quote-entry)<=-StopDistance) Close(stamp,fill,"stop_at_entry");
         }
      }
   }
   if(current<end)
   {
      highMid=MathMax(highMid,mid);
      lowMid=MathMin(lowMid,mid);
   }
   lastMid=mid;
   bucket=current;
   return true;
}

int observations=0;
long previousMillis=0;
bool invalid=false;

void TraceMark(datetime stamp)
{
   observations++;
   PrintFormat("V01MARK,%I64d,%.10f,%.10f,%.10f,%.10f,%d",(long)stamp,cash,equity,equityDD,closedDD,side);
}

// Optional native dispatch on a dedicated user-created synthetic symbol.
void OnTick()
{
   if(ReplayEmbedded || invalid) return;
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick)) { invalid=true; TesterStop(); return; }
   PrintFormat("V01TICK,%d,%I64d,%.17g,%.17g",observations+1,tick.time_msc,tick.bid,tick.ask);
   if(tick.time_msc<previousMillis ||
      tick.time_msc!=1000*(long)tick.time || !Observe(tick.time,tick.bid,tick.ask))
   {
      invalid=true;
      TesterStop();
      return;
   }
   previousMillis=tick.time_msc;
   TraceMark(tick.time);
}

// Mathematical calculations mode supplies no chart ticks.
double OnTester()
{
   if(!ReplayEmbedded)
   {
      if(invalid || observations==0) return -1;
      PrintFormat("V01END,%d",observations);
      return observations;
   }
   string lines[],fields[];
   int count=StringSplit(Fixture,'\n',lines);
   datetime previous=0;
   for(int i=1;i<count;i++)
   {
      StringTrimRight(lines[i]);
      if(lines[i]=="") continue;
      if(StringSplit(lines[i],',',fields)!=3 || StringSubstr(fields[0],19)!="+00:00") return -1;
      string iso=StringSubstr(fields[0],0,19);
      StringReplace(iso,"-",".");
      StringReplace(iso,"T"," ");
      datetime stamp=StringToTime(iso);
      if(stamp<=0 || stamp<previous || !Observe(stamp,StringToDouble(fields[1]),StringToDouble(fields[2]))) return -1;
      previous=stamp;
      TraceMark(stamp);
   }
   PrintFormat("V01END,%d",observations);
   return observations;
}
