
export type ingestStatus = {
    type: 'success' | 'error';
    msg: string;
};

export type message = {
    role: 'user' | 'ai';
    content: string;
    isError?: boolean;
}