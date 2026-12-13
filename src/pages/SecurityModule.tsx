import React from 'react';
import { motion } from 'framer-motion';
import { Shield, Lock, Eye, AlertTriangle, CheckCircle } from 'lucide-react';
import { useJasperStore } from '../store/jasperStore';
import { t } from '../i18n/translations';

export const SecurityModule: React.FC = () => {
  const { lang } = useJasperStore();
  
  const securityItems = [
    { icon: Lock, name: lang === 'ar' ? 'تشفير البيانات' : 'Data Encryption', status: 'active', level: 'AES-256' },
    { icon: Eye, name: lang === 'ar' ? 'مراقبة الوصول' : 'Access Monitoring', status: 'active', level: 'Real-time' },
    { icon: Shield, name: lang === 'ar' ? 'حماية الصوت' : 'Voice Protection', status: 'active', level: 'resemblyzer' },
    { icon: AlertTriangle, name: lang === 'ar' ? 'كشف التهديدات' : 'Threat Detection', status: 'active', level: 'ML-based' },
  ];
  
  const threats = [
    { time: '14:32', type: lang === 'ar' ? 'محاولة وصول غير مصرح' : 'Unauthorized access attempt', source: '192.168.1.45', blocked: true },
    { time: '12:15', type: lang === 'ar' ? 'نمط غريب في الطلبات' : 'Unusual request pattern', source: 'internal', blocked: true },
  ];
  
  return (
    <div className="max-w-4xl mx-auto p-4">
      <div className="flex items-center gap-2 mb-6">
        <Shield size={20} className="text-yellow-400" />
        <h2 className="orbitron text-sm tracking-widest text-yellow-300">SECURITY</h2>
      </div>
      
      {/* Status Overview */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        {securityItems.map((item, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="p-4 bg-black/30 border border-yellow-500/15 rounded-lg"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <item.icon size={18} className="text-yellow-400" />
                <div>
                  <h3 className="text-sm text-white">{item.name}</h3>
                  <p className="text-[10px] text-gray-500">{item.level}</p>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
                <span className="text-[10px] text-green-400">{t('active', lang)}</span>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
      
      {/* Recent Threats */}
      <div className="p-4 bg-black/30 border border-yellow-500/15 rounded-lg">
        <h3 className="orbitron text-xs text-yellow-300 mb-3 tracking-wider">
          {lang === 'ar' ? 'التهديدات الأخيرة' : 'Recent Threats'}
        </h3>
        <div className="space-y-2">
          {threats.map((threat, i) => (
            <div key={i} className="flex items-center justify-between p-2 bg-black/30 rounded">
              <div className="flex items-center gap-3">
                <span className="text-[10px] text-gray-500 w-10">{threat.time}</span>
                <span className="text-xs text-gray-300">{threat.type}</span>
                <span className="text-[10px] text-gray-600">{threat.source}</span>
              </div>
              <CheckCircle size={14} className="text-green-400" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
