import type {
  SkillData,
  TrendPoint,
  CountryData,
  RoleData,
  EmploymentTypeData,
  SalaryData,
  SkillGapItem,
  ChatMessage,
} from '../types';

// ============================================================
// Market Overview Data
// ============================================================

export const kpiMetrics = {
  totalJobPostings: 24_837,
  remoteJobs: 8_412,
  companiesHiring: 3_291,
  skillsIdentified: 487,
  totalJobPostingsChange: 12.4,
  remoteJobsChange: 18.7,
  companiesHiringChange: 5.2,
  skillsIdentifiedChange: 8.1,
};

export const jobPostingTrend: TrendPoint[] = [
  { month: 'Jan 2026', count: 1820 },
  { month: 'Feb 2026', count: 1950 },
  { month: 'Mar 2026', count: 2210 },
  { month: 'Apr 2026', count: 2080 },
  { month: 'May 2026', count: 2340 },
  { month: 'Jun 2026', count: 2510 },
  { month: 'Jul 2026', count: 2290 },
  { month: 'Aug 2026', count: 2680 },
  { month: 'Sep 2026', count: 2820 },
  { month: 'Oct 2026', count: 2730 },
  { month: 'Nov 2026', count: 2407 },
];

export const jobsByRole: RoleData[] = [
  { role: 'Software Engineer', count: 5420 },
  { role: 'Data Engineer', count: 3180 },
  { role: 'DevOps Engineer', count: 2740 },
  { role: 'Frontend Developer', count: 2530 },
  { role: 'Data Scientist', count: 2210 },
  { role: 'Backend Developer', count: 2080 },
  { role: 'ML Engineer', count: 1890 },
  { role: 'Cloud Architect', count: 1420 },
  { role: 'Product Manager', count: 1310 },
  { role: 'QA Engineer', count: 1057 },
];

export const topSkills: SkillData[] = [
  { name: 'Python', category: 'Language', demand_count: 8420, growth_percent: 15.2, avg_salary: 142000, associated_skills: ['SQL', 'TensorFlow', 'AWS', 'Docker', 'Pandas'], roles: ['Data Scientist', 'ML Engineer', 'Backend Developer', 'Data Engineer'] },
  { name: 'JavaScript', category: 'Language', demand_count: 7850, growth_percent: 8.4, avg_salary: 135000, associated_skills: ['React', 'Node.js', 'TypeScript', 'HTML', 'CSS'], roles: ['Frontend Developer', 'Full Stack Developer', 'Software Engineer'] },
  { name: 'AWS', category: 'Cloud', demand_count: 6930, growth_percent: 22.1, avg_salary: 155000, associated_skills: ['Docker', 'Kubernetes', 'Terraform', 'Python', 'Linux'], roles: ['Cloud Architect', 'DevOps Engineer', 'Software Engineer', 'Data Engineer'] },
  { name: 'SQL', category: 'Database', demand_count: 6710, growth_percent: 5.3, avg_salary: 128000, associated_skills: ['Python', 'PostgreSQL', 'Oracle', 'ETL', 'Power BI'], roles: ['Data Engineer', 'Data Analyst', 'Backend Developer', 'DBA'] },
  { name: 'React', category: 'Framework', demand_count: 5820, growth_percent: 12.8, avg_salary: 140000, associated_skills: ['TypeScript', 'JavaScript', 'Next.js', 'Redux', 'Tailwind CSS'], roles: ['Frontend Developer', 'Full Stack Developer', 'Software Engineer'] },
  { name: 'Docker', category: 'DevOps', demand_count: 5340, growth_percent: 19.5, avg_salary: 148000, associated_skills: ['Kubernetes', 'AWS', 'Linux', 'CI/CD', 'Terraform'], roles: ['DevOps Engineer', 'Cloud Architect', 'Software Engineer', 'SRE'] },
  { name: 'TypeScript', category: 'Language', demand_count: 4980, growth_percent: 28.3, avg_salary: 143000, associated_skills: ['React', 'Node.js', 'JavaScript', 'Next.js', 'Angular'], roles: ['Frontend Developer', 'Full Stack Developer', 'Software Engineer'] },
  { name: 'Kubernetes', category: 'DevOps', demand_count: 4620, growth_percent: 24.7, avg_salary: 158000, associated_skills: ['Docker', 'AWS', 'Terraform', 'Helm', 'Linux'], roles: ['DevOps Engineer', 'Cloud Architect', 'SRE', 'Platform Engineer'] },
  { name: 'Java', category: 'Language', demand_count: 4510, growth_percent: 3.1, avg_salary: 138000, associated_skills: ['Spring Boot', 'Microservices', 'SQL', 'Maven', 'REST APIs'], roles: ['Software Engineer', 'Backend Developer', 'Full Stack Developer'] },
  { name: 'Terraform', category: 'DevOps', demand_count: 3890, growth_percent: 31.2, avg_salary: 156000, associated_skills: ['AWS', 'Docker', 'Kubernetes', 'Ansible', 'GCP'], roles: ['DevOps Engineer', 'Cloud Architect', 'SRE', 'Platform Engineer'] },
  { name: 'Node.js', category: 'Framework', demand_count: 3750, growth_percent: 10.6, avg_salary: 136000, associated_skills: ['JavaScript', 'TypeScript', 'Express', 'MongoDB', 'REST APIs'], roles: ['Backend Developer', 'Full Stack Developer', 'Software Engineer'] },
  { name: 'Go', category: 'Language', demand_count: 3420, growth_percent: 35.8, avg_salary: 160000, associated_skills: ['Kubernetes', 'Docker', 'gRPC', 'Microservices', 'Linux'], roles: ['Backend Developer', 'DevOps Engineer', 'SRE', 'Platform Engineer'] },
  { name: 'Azure', category: 'Cloud', demand_count: 3280, growth_percent: 20.4, avg_salary: 152000, associated_skills: ['C#', 'PowerShell', 'Docker', 'Kubernetes', 'Terraform'], roles: ['Cloud Architect', 'DevOps Engineer', 'Software Engineer'] },
  { name: 'TensorFlow', category: 'AI/ML', demand_count: 2910, growth_percent: 18.9, avg_salary: 162000, associated_skills: ['Python', 'PyTorch', 'Keras', 'NumPy', 'Scikit-learn'], roles: ['ML Engineer', 'Data Scientist', 'AI Researcher'] },
  { name: 'PostgreSQL', category: 'Database', demand_count: 2780, growth_percent: 14.2, avg_salary: 134000, associated_skills: ['SQL', 'Python', 'Django', 'Node.js', 'Redis'], roles: ['Backend Developer', 'Data Engineer', 'DBA', 'Full Stack Developer'] },
  { name: 'Rust', category: 'Language', demand_count: 1820, growth_percent: 48.5, avg_salary: 168000, associated_skills: ['WebAssembly', 'C++', 'Systems Programming', 'Linux', 'Go'], roles: ['Systems Engineer', 'Backend Developer', 'Blockchain Developer'] },
  { name: 'GCP', category: 'Cloud', demand_count: 2650, growth_percent: 25.3, avg_salary: 154000, associated_skills: ['BigQuery', 'Kubernetes', 'Python', 'Terraform', 'Docker'], roles: ['Cloud Architect', 'Data Engineer', 'ML Engineer', 'DevOps Engineer'] },
  { name: 'Spark', category: 'Data', demand_count: 2420, growth_percent: 11.8, avg_salary: 155000, associated_skills: ['Python', 'Scala', 'SQL', 'Hadoop', 'Kafka'], roles: ['Data Engineer', 'Data Scientist', 'ML Engineer'] },
  { name: 'CI/CD', category: 'DevOps', demand_count: 3100, growth_percent: 16.4, avg_salary: 145000, associated_skills: ['Jenkins', 'GitHub Actions', 'Docker', 'Kubernetes', 'Terraform'], roles: ['DevOps Engineer', 'Software Engineer', 'SRE'] },
  { name: 'Next.js', category: 'Framework', demand_count: 2180, growth_percent: 42.1, avg_salary: 145000, associated_skills: ['React', 'TypeScript', 'Tailwind CSS', 'Vercel', 'Node.js'], roles: ['Frontend Developer', 'Full Stack Developer'] },
];

export const skillCategories = ['All', 'Language', 'Framework', 'Cloud', 'DevOps', 'Database', 'AI/ML', 'Data'];

export const employmentTypes: EmploymentTypeData[] = [
  { type: 'Full-time', count: 18640, percentage: 75.1 },
  { type: 'Contract', count: 3480, percentage: 14.0 },
  { type: 'Part-time', count: 1490, percentage: 6.0 },
  { type: 'Freelance', count: 820, percentage: 3.3 },
  { type: 'Internship', count: 407, percentage: 1.6 },
];

export const countryDistribution: CountryData[] = [
  { country: 'United States', count: 9420, percentage: 37.9 },
  { country: 'United Kingdom', count: 3180, percentage: 12.8 },
  { country: 'Germany', count: 2650, percentage: 10.7 },
  { country: 'India', count: 2340, percentage: 9.4 },
  { country: 'Canada', count: 1890, percentage: 7.6 },
  { country: 'Netherlands', count: 1210, percentage: 4.9 },
  { country: 'Australia', count: 1080, percentage: 4.3 },
  { country: 'France', count: 920, percentage: 3.7 },
  { country: 'Singapore', count: 780, percentage: 3.1 },
  { country: 'Others', count: 1367, percentage: 5.5 },
];

// ============================================================
// Salary Intelligence Data
// ============================================================

export const salaryByRole: SalaryData[] = [
  { role: 'ML Engineer', min: 125000, median: 172000, max: 240000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Cloud Architect', min: 130000, median: 168000, max: 230000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Senior', remote: false },
  { role: 'Data Scientist', min: 110000, median: 155000, max: 210000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'DevOps Engineer', min: 105000, median: 148000, max: 200000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Software Engineer', min: 95000, median: 142000, max: 210000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Frontend Developer', min: 85000, median: 130000, max: 185000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Backend Developer', min: 90000, median: 138000, max: 195000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Data Engineer', min: 100000, median: 145000, max: 200000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'QA Engineer', min: 72000, median: 105000, max: 150000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
  { role: 'Product Manager', min: 100000, median: 150000, max: 215000, currency: 'USD', period: 'yearly', country: 'United States', experience_level: 'Mid', remote: false },
];

export const salaryByCountry: { country: string; median: number; currency: string }[] = [
  { country: 'United States', median: 148000, currency: 'USD' },
  { country: 'Switzerland', median: 138000, currency: 'USD' },
  { country: 'Australia', median: 118000, currency: 'USD' },
  { country: 'Canada', median: 112000, currency: 'USD' },
  { country: 'United Kingdom', median: 95000, currency: 'USD' },
  { country: 'Germany', median: 88000, currency: 'USD' },
  { country: 'Netherlands', median: 85000, currency: 'USD' },
  { country: 'Singapore', median: 82000, currency: 'USD' },
  { country: 'France', median: 72000, currency: 'USD' },
  { country: 'India', median: 32000, currency: 'USD' },
];

export const salaryByExperience: { level: string; min: number; median: number; max: number }[] = [
  { level: 'Entry', min: 55000, median: 78000, max: 105000 },
  { level: 'Mid', min: 85000, median: 125000, max: 170000 },
  { level: 'Senior', min: 120000, median: 165000, max: 225000 },
  { level: 'Lead', min: 145000, median: 192000, max: 260000 },
  { level: 'Executive', min: 180000, median: 245000, max: 350000 },
];

export const remoteVsOnsiteSalary: { type: string; median: number; count: number }[] = [
  { type: 'Remote', median: 148000, count: 8412 },
  { type: 'Hybrid', median: 142000, count: 7215 },
  { type: 'On-site', median: 135000, count: 9210 },
];

export const salaryDistribution: { range: string; count: number }[] = [
  { range: '$40K-$60K', count: 1240 },
  { range: '$60K-$80K', count: 2890 },
  { range: '$80K-$100K', count: 4320 },
  { range: '$100K-$120K', count: 5180 },
  { range: '$120K-$140K', count: 4210 },
  { range: '$140K-$160K', count: 3150 },
  { range: '$160K-$180K', count: 1870 },
  { range: '$180K-$200K', count: 1020 },
  { range: '$200K+', count: 957 },
];

// ============================================================
// Remote Intelligence Data
// ============================================================

export const remoteJobTrend: TrendPoint[] = [
  { month: 'Jan 2026', count: 620 },
  { month: 'Feb 2026', count: 680 },
  { month: 'Mar 2026', count: 745 },
  { month: 'Apr 2026', count: 710 },
  { month: 'May 2026', count: 790 },
  { month: 'Jun 2026', count: 850 },
  { month: 'Jul 2026', count: 810 },
  { month: 'Aug 2026', count: 920 },
  { month: 'Sep 2026', count: 970 },
  { month: 'Oct 2026', count: 940 },
  { month: 'Nov 2026', count: 877 },
];

export const remoteByCountry: CountryData[] = [
  { country: 'United States', count: 3250, percentage: 38.6 },
  { country: 'United Kingdom', count: 1420, percentage: 16.9 },
  { country: 'Germany', count: 890, percentage: 10.6 },
  { country: 'Canada', count: 780, percentage: 9.3 },
  { country: 'Netherlands', count: 520, percentage: 6.2 },
  { country: 'Australia', count: 410, percentage: 4.9 },
  { country: 'India', count: 380, percentage: 4.5 },
  { country: 'France', count: 310, percentage: 3.7 },
  { country: 'Others', count: 452, percentage: 5.4 },
];

export const remoteJobTitles: RoleData[] = [
  { role: 'Software Engineer', count: 2180 },
  { role: 'Frontend Developer', count: 1340 },
  { role: 'Data Scientist', count: 1120 },
  { role: 'DevOps Engineer', count: 980 },
  { role: 'Backend Developer', count: 870 },
  { role: 'ML Engineer', count: 650 },
  { role: 'Product Manager', count: 540 },
  { role: 'Data Engineer', count: 420 },
  { role: 'QA Engineer', count: 312 },
];

export const remoteSkillDemand: { skill: string; count: number }[] = [
  { skill: 'Python', count: 3420 },
  { skill: 'JavaScript', count: 3180 },
  { skill: 'React', count: 2650 },
  { skill: 'AWS', count: 2410 },
  { skill: 'TypeScript', count: 2280 },
  { skill: 'Docker', count: 1980 },
  { skill: 'Node.js', count: 1750 },
  { skill: 'SQL', count: 1620 },
  { skill: 'Kubernetes', count: 1340 },
  { skill: 'Go', count: 980 },
];

export const remoteKPIs = {
  totalRemote: 8412,
  remotePercentage: 33.9,
  avgRemoteSalary: 148000,
  topRemoteCountry: 'United States',
  remoteGrowth: 18.7,
};

// ============================================================
// Skill Gap Analyzer Data
// ============================================================

export const targetRoles = [
  'Software Engineer',
  'Frontend Developer',
  'Backend Developer',
  'Full Stack Developer',
  'Data Scientist',
  'Data Engineer',
  'ML Engineer',
  'DevOps Engineer',
  'Cloud Architect',
  'SRE',
  'Product Manager',
  'QA Engineer',
];

export const roleSkillRequirements: Record<string, { skill: string; importance: 'Critical' | 'Important' | 'Nice to have'; demand_percent: number }[]> = {
  'Software Engineer': [
    { skill: 'Python', importance: 'Critical', demand_percent: 82 },
    { skill: 'JavaScript', importance: 'Critical', demand_percent: 78 },
    { skill: 'SQL', importance: 'Critical', demand_percent: 75 },
    { skill: 'Git', importance: 'Critical', demand_percent: 90 },
    { skill: 'Docker', importance: 'Important', demand_percent: 65 },
    { skill: 'AWS', importance: 'Important', demand_percent: 60 },
    { skill: 'React', importance: 'Important', demand_percent: 55 },
    { skill: 'TypeScript', importance: 'Important', demand_percent: 52 },
    { skill: 'CI/CD', importance: 'Nice to have', demand_percent: 45 },
    { skill: 'Kubernetes', importance: 'Nice to have', demand_percent: 38 },
  ],
  'Frontend Developer': [
    { skill: 'JavaScript', importance: 'Critical', demand_percent: 95 },
    { skill: 'React', importance: 'Critical', demand_percent: 88 },
    { skill: 'TypeScript', importance: 'Critical', demand_percent: 82 },
    { skill: 'HTML', importance: 'Critical', demand_percent: 92 },
    { skill: 'CSS', importance: 'Critical', demand_percent: 90 },
    { skill: 'Next.js', importance: 'Important', demand_percent: 55 },
    { skill: 'Tailwind CSS', importance: 'Important', demand_percent: 50 },
    { skill: 'Git', importance: 'Important', demand_percent: 85 },
    { skill: 'Testing', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'GraphQL', importance: 'Nice to have', demand_percent: 30 },
  ],
  'Backend Developer': [
    { skill: 'Python', importance: 'Critical', demand_percent: 80 },
    { skill: 'SQL', importance: 'Critical', demand_percent: 85 },
    { skill: 'Node.js', importance: 'Critical', demand_percent: 68 },
    { skill: 'REST APIs', importance: 'Critical', demand_percent: 88 },
    { skill: 'Git', importance: 'Critical', demand_percent: 90 },
    { skill: 'Docker', importance: 'Important', demand_percent: 62 },
    { skill: 'PostgreSQL', importance: 'Important', demand_percent: 58 },
    { skill: 'AWS', importance: 'Important', demand_percent: 55 },
    { skill: 'Redis', importance: 'Nice to have', demand_percent: 35 },
    { skill: 'Kafka', importance: 'Nice to have', demand_percent: 28 },
  ],
  'Full Stack Developer': [
    { skill: 'JavaScript', importance: 'Critical', demand_percent: 90 },
    { skill: 'React', importance: 'Critical', demand_percent: 82 },
    { skill: 'Node.js', importance: 'Critical', demand_percent: 78 },
    { skill: 'SQL', importance: 'Critical', demand_percent: 75 },
    { skill: 'TypeScript', importance: 'Important', demand_percent: 68 },
    { skill: 'Git', importance: 'Critical', demand_percent: 88 },
    { skill: 'Docker', importance: 'Important', demand_percent: 55 },
    { skill: 'AWS', importance: 'Important', demand_percent: 50 },
    { skill: 'MongoDB', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'GraphQL', importance: 'Nice to have', demand_percent: 32 },
  ],
  'Data Scientist': [
    { skill: 'Python', importance: 'Critical', demand_percent: 95 },
    { skill: 'SQL', importance: 'Critical', demand_percent: 82 },
    { skill: 'TensorFlow', importance: 'Important', demand_percent: 65 },
    { skill: 'Scikit-learn', importance: 'Important', demand_percent: 60 },
    { skill: 'Pandas', importance: 'Critical', demand_percent: 88 },
    { skill: 'Statistics', importance: 'Critical', demand_percent: 90 },
    { skill: 'PyTorch', importance: 'Important', demand_percent: 55 },
    { skill: 'R', importance: 'Nice to have', demand_percent: 38 },
    { skill: 'Spark', importance: 'Nice to have', demand_percent: 35 },
    { skill: 'Tableau', importance: 'Nice to have', demand_percent: 30 },
  ],
  'Data Engineer': [
    { skill: 'Python', importance: 'Critical', demand_percent: 88 },
    { skill: 'SQL', importance: 'Critical', demand_percent: 92 },
    { skill: 'Spark', importance: 'Critical', demand_percent: 75 },
    { skill: 'AWS', importance: 'Important', demand_percent: 68 },
    { skill: 'Kafka', importance: 'Important', demand_percent: 58 },
    { skill: 'Airflow', importance: 'Important', demand_percent: 55 },
    { skill: 'Docker', importance: 'Important', demand_percent: 52 },
    { skill: 'ETL', importance: 'Critical', demand_percent: 80 },
    { skill: 'PostgreSQL', importance: 'Nice to have', demand_percent: 45 },
    { skill: 'dbt', importance: 'Nice to have', demand_percent: 38 },
  ],
  'ML Engineer': [
    { skill: 'Python', importance: 'Critical', demand_percent: 95 },
    { skill: 'TensorFlow', importance: 'Critical', demand_percent: 78 },
    { skill: 'PyTorch', importance: 'Critical', demand_percent: 75 },
    { skill: 'Docker', importance: 'Important', demand_percent: 62 },
    { skill: 'AWS', importance: 'Important', demand_percent: 58 },
    { skill: 'Kubernetes', importance: 'Important', demand_percent: 48 },
    { skill: 'MLOps', importance: 'Important', demand_percent: 55 },
    { skill: 'SQL', importance: 'Important', demand_percent: 60 },
    { skill: 'Spark', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'Go', importance: 'Nice to have', demand_percent: 25 },
  ],
  'DevOps Engineer': [
    { skill: 'Docker', importance: 'Critical', demand_percent: 90 },
    { skill: 'Kubernetes', importance: 'Critical', demand_percent: 82 },
    { skill: 'AWS', importance: 'Critical', demand_percent: 85 },
    { skill: 'Terraform', importance: 'Critical', demand_percent: 78 },
    { skill: 'CI/CD', importance: 'Critical', demand_percent: 88 },
    { skill: 'Linux', importance: 'Critical', demand_percent: 92 },
    { skill: 'Python', importance: 'Important', demand_percent: 65 },
    { skill: 'Ansible', importance: 'Important', demand_percent: 55 },
    { skill: 'Prometheus', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'Go', importance: 'Nice to have', demand_percent: 35 },
  ],
  'Cloud Architect': [
    { skill: 'AWS', importance: 'Critical', demand_percent: 92 },
    { skill: 'Azure', importance: 'Important', demand_percent: 68 },
    { skill: 'GCP', importance: 'Important', demand_percent: 55 },
    { skill: 'Terraform', importance: 'Critical', demand_percent: 82 },
    { skill: 'Kubernetes', importance: 'Critical', demand_percent: 78 },
    { skill: 'Docker', importance: 'Important', demand_percent: 72 },
    { skill: 'Networking', importance: 'Critical', demand_percent: 85 },
    { skill: 'Security', importance: 'Important', demand_percent: 70 },
    { skill: 'Python', importance: 'Nice to have', demand_percent: 50 },
    { skill: 'Serverless', importance: 'Nice to have', demand_percent: 42 },
  ],
  'SRE': [
    { skill: 'Linux', importance: 'Critical', demand_percent: 92 },
    { skill: 'Kubernetes', importance: 'Critical', demand_percent: 85 },
    { skill: 'Docker', importance: 'Critical', demand_percent: 88 },
    { skill: 'Python', importance: 'Important', demand_percent: 72 },
    { skill: 'Terraform', importance: 'Important', demand_percent: 68 },
    { skill: 'Prometheus', importance: 'Important', demand_percent: 62 },
    { skill: 'AWS', importance: 'Critical', demand_percent: 80 },
    { skill: 'Go', importance: 'Important', demand_percent: 55 },
    { skill: 'CI/CD', importance: 'Nice to have', demand_percent: 58 },
    { skill: 'Grafana', importance: 'Nice to have', demand_percent: 48 },
  ],
  'Product Manager': [
    { skill: 'SQL', importance: 'Important', demand_percent: 55 },
    { skill: 'Data Analysis', importance: 'Critical', demand_percent: 78 },
    { skill: 'A/B Testing', importance: 'Important', demand_percent: 62 },
    { skill: 'Jira', importance: 'Important', demand_percent: 72 },
    { skill: 'Roadmapping', importance: 'Critical', demand_percent: 85 },
    { skill: 'User Research', importance: 'Critical', demand_percent: 80 },
    { skill: 'Agile', importance: 'Critical', demand_percent: 88 },
    { skill: 'Figma', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'Python', importance: 'Nice to have', demand_percent: 30 },
    { skill: 'Tableau', importance: 'Nice to have', demand_percent: 35 },
  ],
  'QA Engineer': [
    { skill: 'Selenium', importance: 'Critical', demand_percent: 78 },
    { skill: 'Python', importance: 'Important', demand_percent: 65 },
    { skill: 'JavaScript', importance: 'Important', demand_percent: 58 },
    { skill: 'SQL', importance: 'Important', demand_percent: 62 },
    { skill: 'CI/CD', importance: 'Important', demand_percent: 55 },
    { skill: 'API Testing', importance: 'Critical', demand_percent: 82 },
    { skill: 'Git', importance: 'Important', demand_percent: 75 },
    { skill: 'Docker', importance: 'Nice to have', demand_percent: 38 },
    { skill: 'Cypress', importance: 'Nice to have', demand_percent: 42 },
    { skill: 'Performance Testing', importance: 'Nice to have', demand_percent: 35 },
  ],
};

export const learningTimeMap: Record<string, string> = {
  'Critical': '4-8 weeks',
  'Important': '2-4 weeks',
  'Nice to have': '1-2 weeks',
};

// ============================================================
// AI Career Assistant Mock Responses
// ============================================================

export const suggestedQuestions = [
  'What are the top paying tech roles in 2026?',
  'Which skills are growing fastest?',
  'How does remote work affect salary?',
  'What skills do I need for a Data Engineer role?',
  'Compare Python vs JavaScript job demand',
  'What is the job market outlook for ML Engineers?',
];

export const mockChatResponses: Record<string, { content: string; data?: ChatMessage['data'] }> = {
  'What are the top paying tech roles in 2026?': {
    content: 'Based on our analysis of 24,837 job postings, here are the highest-paying tech roles in 2026:',
    data: {
      type: 'table',
      title: 'Top Paying Tech Roles (USD, Yearly)',
      headers: ['Role', 'Median Salary', 'Max Salary'],
      rows: [
        ['ML Engineer', '$172,000', '$240,000'],
        ['Cloud Architect', '$168,000', '$230,000'],
        ['Data Scientist', '$155,000', '$210,000'],
        ['Product Manager', '$150,000', '$215,000'],
        ['DevOps Engineer', '$148,000', '$200,000'],
      ],
    },
  },
  'Which skills are growing fastest?': {
    content: 'Here are the fastest-growing skills by demand increase over the past 12 months:',
    data: {
      type: 'table',
      title: 'Fastest Growing Skills',
      headers: ['Skill', 'Growth %', 'Job Count'],
      rows: [
        ['Rust', '+48.5%', '1,820'],
        ['Next.js', '+42.1%', '2,180'],
        ['Go', '+35.8%', '3,420'],
        ['Terraform', '+31.2%', '3,890'],
        ['TypeScript', '+28.3%', '4,980'],
      ],
    },
  },
  'How does remote work affect salary?': {
    content: 'Remote roles tend to offer higher median salaries compared to hybrid and on-site positions. This reflects the competitive market for remote talent and the access to higher-paying geographic markets.',
    data: {
      type: 'table',
      title: 'Salary by Work Type',
      headers: ['Work Type', 'Median Salary', 'Job Count'],
      rows: [
        ['Remote', '$148,000', '8,412'],
        ['Hybrid', '$142,000', '7,215'],
        ['On-site', '$135,000', '9,210'],
      ],
    },
  },
  'What skills do I need for a Data Engineer role?': {
    content: 'To become a Data Engineer, you should focus on these critical and important skills based on current job market demand:',
    data: {
      type: 'list',
      title: 'Data Engineer Required Skills',
      items: [
        '🔴 SQL (92% of postings) — Critical',
        '🔴 Python (88%) — Critical',
        '🔴 ETL (80%) — Critical',
        '🔴 Spark (75%) — Critical',
        '🟡 AWS (68%) — Important',
        '🟡 Kafka (58%) — Important',
        '🟡 Airflow (55%) — Important',
        '🟡 Docker (52%) — Important',
        '🟢 PostgreSQL (45%) — Nice to have',
        '🟢 dbt (38%) — Nice to have',
      ],
    },
  },
  'Compare Python vs JavaScript job demand': {
    content: 'Both Python and JavaScript remain dominant languages, but they serve different market segments. Python leads in data science and ML roles, while JavaScript dominates frontend and full-stack development.',
    data: {
      type: 'table',
      title: 'Python vs JavaScript Comparison',
      headers: ['Metric', 'Python', 'JavaScript'],
      rows: [
        ['Job Postings', '8,420', '7,850'],
        ['Growth Rate', '+15.2%', '+8.4%'],
        ['Avg Salary', '$142,000', '$135,000'],
        ['Remote %', '38%', '42%'],
        ['Top Roles', 'Data/ML/Backend', 'Frontend/Fullstack'],
      ],
    },
  },
  'What is the job market outlook for ML Engineers?': {
    content: 'ML Engineering is one of the fastest-growing and highest-paying roles in tech. The demand is driven by enterprise AI adoption, generative AI products, and MLOps maturity.',
    data: {
      type: 'card',
      title: 'ML Engineer Market Outlook',
      items: [
        'Job Postings: 1,890 (↑24.3% YoY)',
        'Median Salary: $172,000/yr (USD)',
        'Remote Availability: 34% of postings',
        'Top Skills: Python, TensorFlow, PyTorch, Docker, AWS',
        'Key Trend: MLOps and production ML skills gaining priority',
        'Outlook: Strong growth expected through 2027',
      ],
    },
  },
};

export const defaultChatResponse = {
  content: 'Based on our current market data analysis, I can provide insights on job trends, skill demand, salary benchmarks, and career paths. Try asking about specific roles, skills, or market comparisons for detailed analysis.',
  data: undefined,
};

// ============================================================
// All available skills (for autocomplete/selection)
// ============================================================

export const allSkills = [
  'Python', 'JavaScript', 'TypeScript', 'Java', 'Go', 'Rust', 'C++', 'C#', 'Ruby', 'PHP', 'Scala', 'Kotlin', 'Swift',
  'React', 'Next.js', 'Angular', 'Vue.js', 'Node.js', 'Express', 'Django', 'Flask', 'Spring Boot', 'FastAPI',
  'AWS', 'Azure', 'GCP', 'Docker', 'Kubernetes', 'Terraform', 'Ansible', 'Jenkins',
  'SQL', 'PostgreSQL', 'MongoDB', 'Redis', 'Oracle', 'MySQL', 'DynamoDB', 'Cassandra',
  'TensorFlow', 'PyTorch', 'Scikit-learn', 'Pandas', 'NumPy', 'Keras',
  'Spark', 'Kafka', 'Airflow', 'dbt', 'ETL', 'Hadoop',
  'Git', 'CI/CD', 'Linux', 'REST APIs', 'GraphQL', 'gRPC', 'Microservices',
  'HTML', 'CSS', 'Tailwind CSS', 'Redux', 'Webpack', 'Vite',
  'Selenium', 'Cypress', 'Testing', 'API Testing', 'Performance Testing',
  'Agile', 'Jira', 'Figma', 'Tableau', 'Power BI',
  'Data Analysis', 'Statistics', 'A/B Testing', 'User Research', 'Roadmapping',
  'Networking', 'Security', 'Serverless', 'WebAssembly', 'Systems Programming',
  'MLOps', 'Prometheus', 'Grafana', 'Helm', 'Vercel',
  'BigQuery', 'Snowflake', 'Databricks',
];
