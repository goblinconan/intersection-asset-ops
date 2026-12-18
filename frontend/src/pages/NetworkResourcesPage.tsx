/** 网络资源（P2）：网络域下的地址池、VLAN、网段与 IP 地址。 */

import { useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi, type OptionItem } from "../api/assetMaster";
import { errorMessage } from "../api/client";
import {
  networkApi,
  type AddressPool,
  type IpAddress,
  type Prefix,
  type Vlan,
} from "../api/networkResources";
import { useQuery } from "../api/useQuery";

const EMPTY_PAGE = { items: [], total: 0, page: 1, page_size: 10 };

const POOL_STATUS = [
  { value: "ACTIVE", label: "启用" },
  { value: "RESERVED", label: "预留" },
  { value: "DISABLED", label: "停用" },
];
const VLAN_STATUS = [
  { value: "AVAILABLE", label: "可用" },
  { value: "IN_USE", label: "在用" },
  { value: "RESERVED", label: "预留" },
  { value: "DISABLED", label: "停用" },
];
const PREFIX_STATUS = [
  { value: "PLANNED", label: "已规划" },
  { value: "PENDING_NETWORK", label: "待实施" },
  { value: "ACTIVE", label: "已生效" },
  { value: "DISABLED", label: "停用" },
];
const ADDRESS_STATUS = [
  { value: "AVAILABLE", label: "可用" },
  { value: "RESERVED", label: "保留" },
  { value: "ASSIGNED", label: "已分配" },
  { value: "RELEASED", label: "已释放" },
];

const ADDRESS_COLOR: Record<string, string> = {
  AVAILABLE: "default",
  RESERVED: "blue",
  ASSIGNED: "green",
  RELEASED: "orange",
};

export default function NetworkResourcesPage() {
  const { message } = AntApp.useApp();
  const [tab, setTab] = useState("pools");
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [domainId, setDomainId] = useState<string | undefined>();

  const [poolOpen, setPoolOpen] = useState(false);
  const [vlanOpen, setVlanOpen] = useState(false);
  const [prefixOpen, setPrefixOpen] = useState(false);
  const [addressOpen, setAddressOpen] = useState(false);
  const [bindTarget, setBindTarget] = useState<IpAddress | null>(null);
  const [poolForm] = Form.useForm();
  const [vlanForm] = Form.useForm();
  const [prefixForm] = Form.useForm();
  const [addressForm] = Form.useForm();
  const [bindForm] = Form.useForm();

  const domains = useQuery(() => networkApi.domainOptions(), []);
  const assets = useQuery(() => assetMasterApi.assetOptions(), []);
  const pools = useQuery(
    () =>
      tab === "pools"
        ? networkApi.pools({ page, page_size: 10, keyword, network_domain_id: domainId })
        : Promise.resolve(EMPTY_PAGE as { items: AddressPool[]; total: number; page: number; page_size: number }),
    [tab, page, keyword, domainId],
  );
  const vlans = useQuery(
    () =>
      tab === "vlans"
        ? networkApi.vlans({ page, page_size: 10, keyword, network_domain_id: domainId })
        : Promise.resolve(EMPTY_PAGE as { items: Vlan[]; total: number; page: number; page_size: number }),
    [tab, page, keyword, domainId],
  );
  const prefixes = useQuery(
    () =>
      tab === "prefixes"
        ? networkApi.prefixes({ page, page_size: 10, keyword })
        : Promise.resolve(EMPTY_PAGE as { items: Prefix[]; total: number; page: number; page_size: number }),
    [tab, page, keyword],
  );
  const addresses = useQuery(
    () =>
      tab === "addresses"
        ? networkApi.addresses({ page, page_size: 10, keyword })
        : Promise.resolve(EMPTY_PAGE as { items: IpAddress[]; total: number; page: number; page_size: number }),
    [tab, page, keyword],
  );
  const prefixOptions = useQuery(
    () => (tab === "addresses" ? networkApi.prefixOptions() : Promise.resolve([] as OptionItem[])),
    [tab],
  );
  const poolOptionsData = useQuery(
    () => (tab === "prefixes" ? networkApi.poolOptions() : Promise.resolve([] as OptionItem[])),
    [tab],
  );

  const domainOptions = (domains.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code} ${item.name}`,
  }));
  const poolOptions = (poolOptionsData.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code} ${item.cidr ?? ""}`,
  }));

  async function submitPool() {
    try {
      const values = await poolForm.validateFields();
      await networkApi.createPool(values);
      message.success("地址池已创建");
      setPoolOpen(false);
      poolForm.resetFields();
      pools.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitVlan() {
    try {
      const values = await vlanForm.validateFields();
      await networkApi.createVlan(values);
      message.success("VLAN 已创建");
      setVlanOpen(false);
      vlanForm.resetFields();
      vlans.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitPrefix() {
    try {
      const values = await prefixForm.validateFields();
      await networkApi.createPrefix(values);
      message.success("网段已创建");
      setPrefixOpen(false);
      prefixForm.resetFields();
      prefixes.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitAddress() {
    try {
      const values = await addressForm.validateFields();
      await networkApi.createAddress(values);
      message.success("IP 已登记");
      setAddressOpen(false);
      addressForm.resetFields();
      addresses.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitBind() {
    if (!bindTarget) return;
    try {
      const values = await bindForm.validateFields();
      await networkApi.bindAddress(bindTarget.id, values);
      message.success("IP 已绑定");
      setBindTarget(null);
      bindForm.resetFields();
      addresses.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function releaseAddress(record: IpAddress) {
    try {
      await networkApi.releaseAddress(record.id, { note: "页面解绑" });
      message.success("IP 已解绑");
      addresses.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const poolColumns: TableProps<AddressPool>["columns"] = [
    { title: "编码", dataIndex: "code", width: 150 },
    { title: "名称", dataIndex: "name" },
    { title: "CIDR", dataIndex: "cidr", width: 160 },
    { title: "网络域", dataIndex: "network_domain_name", width: 180 },
    { title: "网段数", dataIndex: "prefix_count", width: 90 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {POOL_STATUS.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
  ];

  const vlanColumns: TableProps<Vlan>["columns"] = [
    { title: "VLAN ID", dataIndex: "vlan_id", width: 100 },
    { title: "名称", dataIndex: "name" },
    { title: "网络域", dataIndex: "network_domain_name", width: 180 },
    { title: "网段数", dataIndex: "prefix_count", width: 90 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag>{VLAN_STATUS.find((item) => item.value === value)?.label ?? value}</Tag>
      ),
    },
    {
      title: "锁定",
      dataIndex: "locked",
      width: 80,
      render: (value: boolean) => (value ? "是" : "否"),
    },
  ];

  const prefixColumns: TableProps<Prefix>["columns"] = [
    { title: "网段", dataIndex: "prefix", width: 170 },
    { title: "类型", dataIndex: "role", width: 90 },
    { title: "地址池", dataIndex: "pool_code", width: 150 },
    { title: "VLAN", dataIndex: "vlan_tag", width: 90 },
    { title: "路口", dataIndex: "site_name", width: 150 },
    { title: "网关", dataIndex: "gateway", width: 140 },
    {
      title: "容量",
      dataIndex: "capacity",
      width: 170,
      render: (value: Prefix["capacity"]) => (
        <span>
          {value.assigned + value.reserved}/{value.usable}（{value.usage_percent}%）
        </span>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag>{PREFIX_STATUS.find((item) => item.value === value)?.label ?? value}</Tag>
      ),
    },
  ];

  const addressColumns: TableProps<IpAddress>["columns"] = [
    { title: "IP 地址", dataIndex: "address", width: 150 },
    { title: "所属网段", dataIndex: "prefix", width: 160 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag color={ADDRESS_COLOR[value]}>
          {ADDRESS_STATUS.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "绑定资产",
      dataIndex: "active_binding",
      render: (value: IpAddress["active_binding"]) => value?.asset_name ?? "-",
    },
    {
      title: "操作",
      width: 170,
      render: (_, record) =>
        record.status === "ASSIGNED" ? (
          <Button type="link" size="small" onClick={() => releaseAddress(record)}>
            解绑
          </Button>
        ) : (
          <Button
            type="link"
            size="small"
            onClick={() => {
              bindForm.resetFields();
              setBindTarget(record);
            }}
          >
            绑定
          </Button>
        ),
    },
  ];

  return (
    <Card
      title="网络资源"
      extra={
        <Space>
          <Select
            allowClear
            placeholder="网络域"
            style={{ width: 200 }}
            value={domainId}
            options={domainOptions}
            onChange={(value) => {
              setPage(1);
              setDomainId(value);
            }}
          />
          <Button
            type="primary"
            onClick={() => {
              if (tab === "pools") {
                poolForm.resetFields();
                poolForm.setFieldsValue({ network_domain_id: domainId, status: "ACTIVE" });
                setPoolOpen(true);
              }
              if (tab === "vlans") {
                vlanForm.resetFields();
                vlanForm.setFieldsValue({ network_domain_id: domainId, status: "AVAILABLE" });
                setVlanOpen(true);
              }
              if (tab === "prefixes") {
                prefixForm.resetFields();
                prefixForm.setFieldsValue({ role: "PRIMARY", sequence: 0, status: "PLANNED" });
                setPrefixOpen(true);
              }
              if (tab === "addresses") {
                addressForm.resetFields();
                addressForm.setFieldsValue({ status: "AVAILABLE" });
                setAddressOpen(true);
              }
            }}
          >
            新建
          </Button>
        </Space>
      }
    >
      <Space style={{ marginBottom: 12 }}>
        <Input.Search
          allowClear
          placeholder="按编码、名称或地址搜索"
          style={{ width: 280 }}
          onSearch={(value) => {
            setPage(1);
            setKeyword(value);
          }}
        />
      </Space>
      <Tabs
        activeKey={tab}
        onChange={(key) => {
          setTab(key);
          setPage(1);
          if (key !== "addresses") setKeyword("");
        }}
        items={[
          {
            key: "pools",
            label: "地址池",
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={pools.loading}
                columns={poolColumns}
                dataSource={pools.data?.items ?? []}
                pagination={{ current: page, pageSize: 10, total: pools.data?.total ?? 0, onChange: setPage }}
              />
            ),
          },
          {
            key: "vlans",
            label: "VLAN",
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={vlans.loading}
                columns={vlanColumns}
                dataSource={vlans.data?.items ?? []}
                pagination={{ current: page, pageSize: 10, total: vlans.data?.total ?? 0, onChange: setPage }}
              />
            ),
          },
          {
            key: "prefixes",
            label: "网段",
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={prefixes.loading}
                columns={prefixColumns}
                dataSource={prefixes.data?.items ?? []}
                pagination={{
                  current: page,
                  pageSize: 10,
                  total: prefixes.data?.total ?? 0,
                  onChange: setPage,
                }}
              />
            ),
          },
          {
            key: "addresses",
            label: "IP 地址",
            children: (
              <Table
                rowKey="id"
                size="small"
                loading={addresses.loading}
                columns={addressColumns}
                dataSource={addresses.data?.items ?? []}
                pagination={{
                  current: page,
                  pageSize: 10,
                  total: addresses.data?.total ?? 0,
                  onChange: setPage,
                }}
              />
            ),
          },
        ]}
      />

      <Modal title="新建地址池" open={poolOpen} onCancel={() => setPoolOpen(false)} onOk={submitPool} destroyOnHidden>
        <Form form={poolForm} layout="vertical">
          <Form.Item name="network_domain_id" label="网络域" rules={[{ required: true, message: "请选择网络域" }]}>
            <Select options={domainOptions} />
          </Form.Item>
          <Form.Item name="code" label="地址池编码" rules={[{ required: true, message: "请输入编码" }]}>
            <Input placeholder="例如 POOL-A" />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="cidr" label="CIDR" rules={[{ required: true, message: "请输入 CIDR" }]}>
            <Input placeholder="例如 10.10.0.0/16" />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={POOL_STATUS} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="新建 VLAN" open={vlanOpen} onCancel={() => setVlanOpen(false)} onOk={submitVlan} destroyOnHidden>
        <Form form={vlanForm} layout="vertical">
          <Form.Item name="network_domain_id" label="网络域" rules={[{ required: true, message: "请选择网络域" }]}>
            <Select options={domainOptions} />
          </Form.Item>
          <Form.Item name="vlan_id" label="VLAN ID" rules={[{ required: true, message: "请输入 VLAN ID" }]}>
            <InputNumber min={1} max={4094} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="name" label="名称">
            <Input />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={VLAN_STATUS} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="新建网段" open={prefixOpen} onCancel={() => setPrefixOpen(false)} onOk={submitPrefix} destroyOnHidden>
        <Form form={prefixForm} layout="vertical">
          <Form.Item name="pool_id" label="地址池" rules={[{ required: true, message: "请选择地址池" }]}>
            <Select options={poolOptions} />
          </Form.Item>
          <Form.Item name="prefix" label="网段" rules={[{ required: true, message: "请输入网段" }]}>
            <Input placeholder="例如 10.10.1.0/24" />
          </Form.Item>
          <Form.Item name="gateway" label="网关">
            <Input placeholder="例如 10.10.1.1" />
          </Form.Item>
          <Space size="middle" style={{ display: "flex" }}>
            <Form.Item name="role" label="类型" style={{ flex: 1 }}>
              <Select
                options={[
                  { value: "PRIMARY", label: "Primary" },
                  { value: "SUB", label: "Sub" },
                ]}
              />
            </Form.Item>
            <Form.Item name="sequence" label="序号" style={{ flex: 1 }}>
              <InputNumber min={0} style={{ width: "100%" }} />
            </Form.Item>
          </Space>
          <Form.Item name="status" label="状态">
            <Select options={PREFIX_STATUS} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="登记 IP" open={addressOpen} onCancel={() => setAddressOpen(false)} onOk={submitAddress} destroyOnHidden>
        <Form form={addressForm} layout="vertical">
          <Form.Item name="prefix_id" label="所属网段" rules={[{ required: true, message: "请选择网段" }]}>
            <Select
              showSearch
              optionFilterProp="label"
              options={(prefixOptions.data ?? []).map((item) => ({
                value: item.id,
                label: `${item.prefix ?? item.code}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="address" label="IP 地址" rules={[{ required: true, message: "请输入 IP" }]}>
            <Input placeholder="例如 10.10.1.10" />
          </Form.Item>
          <Form.Item name="status" label="初始状态">
            <Select options={ADDRESS_STATUS} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`绑定 IP：${bindTarget?.address ?? ""}`}
        open={bindTarget !== null}
        onCancel={() => setBindTarget(null)}
        onOk={submitBind}
        destroyOnHidden
      >
        <Form form={bindForm} layout="vertical">
          <Form.Item name="asset_id" label="资产" rules={[{ required: true, message: "请选择资产" }]}>
            <Select
              showSearch
              optionFilterProp="label"
              options={(assets.data ?? []).map((item) => ({
                value: item.id,
                label: `${item.asset_no} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="note" label="备注">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
